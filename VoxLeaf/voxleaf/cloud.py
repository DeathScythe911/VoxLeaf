"""Real server-side Google Cloud APIs. No key or token is sent to the browser."""
import asyncio
import base64
import html
import json
import os
import time
from pathlib import Path
from urllib.parse import urlencode
import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

SCOPE = 'https://www.googleapis.com/auth/cloud-platform'


class CloudError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


class GoogleCloud:
    def __init__(self):
        self._token = None
        self._token_expiry = 0
        self._lock = asyncio.Lock()
        self._voices = None
        self._voices_expiry = 0

    @property
    def credential_file(self):
        return os.environ.get('GOOGLE_APPLICATION_CREDENTIALS', '')

    @property
    def metadata_enabled(self):
        return bool(os.environ.get('K_SERVICE') or os.environ.get('ADC_USE_METADATA','').lower() == 'true')

    @property
    def ready(self):
        return os.environ.get('ENABLE_GOOGLE_CLOUD', 'false').lower() == 'true' and bool((self.credential_file and Path(self.credential_file).is_file()) or self.metadata_enabled)

    @property
    def ocr_ready(self):
        return self.ready and bool(os.environ.get('GOOGLE_CLOUD_PROJECT') and os.environ.get('GOOGLE_DOCUMENT_AI_PROCESSOR_ID'))

    async def token(self):
        if not self.ready:
            raise CloudError('Google Cloud is not configured. Add a service account or workload identity.', 503)
        if self._token and time.time() < self._token_expiry - 60:
            return self._token
        async with self._lock:
            if self._token and time.time() < self._token_expiry - 60:
                return self._token
            async with httpx.AsyncClient(timeout=20) as client:
                if self.credential_file and Path(self.credential_file).is_file():
                    cred = json.loads(Path(self.credential_file).read_text())
                    if cred.get('type') != 'service_account':
                        raise CloudError('Credential file must be a service account JSON.',503)
                    now = int(time.time())
                    hdr = {'alg':'RS256','typ':'JWT'}
                    body = {'iss':cred['client_email'],'scope':SCOPE,'aud':cred.get('token_uri','https://oauth2.googleapis.com/token'),'iat':now,'exp':now+3600}
                    def b64obj(value):
                        return base64.urlsafe_b64encode(json.dumps(value, separators=(',',':')).encode()).rstrip(b'=').decode()
                    unsigned = f'{b64obj(hdr)}.{b64obj(body)}'
                    key = serialization.load_pem_private_key(cred['private_key'].encode(),password=None)
                    signature = key.sign(unsigned.encode(),padding.PKCS1v15(),hashes.SHA256())
                    assertion = unsigned+'.'+base64.urlsafe_b64encode(signature).rstrip(b'=').decode()
                    resp=await client.post(body['aud'],data={'grant_type':'urn:ietf:params:oauth:grant-type:jwt-bearer','assertion':assertion})
                else:
                    resp=await client.get('http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token',headers={'Metadata-Flavor':'Google'})
                if resp.status_code >= 400:
                    raise CloudError('Unable to authenticate with Google Cloud. Check credentials, IAM, and billing.',503)
                data=resp.json()
                self._token=data['access_token']
                self._token_expiry=time.time()+int(data.get('expires_in',3500))
                return self._token

    async def request(self, method, url, *, payload=None, params=None, timeout=40):
        token=await self.token()
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp=await client.request(method,url,headers={'Authorization':f'Bearer {token}'},json=payload,params=params)
            if resp.status_code>=400:
                try:
                    detail=resp.json().get('error',{}).get('message','API request failed')
                except ValueError:
                    detail='API request failed'
                # Don't leak tokens, request bodies or internal details to browser.
                raise CloudError(f'Google Cloud request failed ({resp.status_code}): {str(detail)[:250]}',502)
            return resp.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise CloudError('Google Cloud network or response error. Try again shortly.',502) from exc

    async def voices(self):
        if self._voices is not None and time.time()<self._voices_expiry:
            return self._voices
        data=await self.request('GET','https://texttospeech.googleapis.com/v1/voices')
        voices=[{'name':v['name'],'languages':v.get('languageCodes',[]),'gender':v.get('ssmlGender','NEUTRAL'),
                 'family': ('Chirp 3 HD' if 'Chirp3-HD' in v['name'] else 'Neural2' if 'Neural2' in v['name'] else 'WaveNet' if 'Wavenet' in v['name'] else 'Standard' if 'Standard' in v['name'] else 'Google'),
                 'supports_pitch_and_speed': 'Chirp3-HD' not in v['name']}
                for v in data.get('voices',[]) if v.get('name')]
        voices.sort(key=lambda v:(0 if v['family']=='Chirp 3 HD' else 1,v['name']))
        self._voices=voices
        self._voices_expiry=time.time()+3600
        return voices

    async def synthesize(self,text,voice,language,speed=1.0,pitch=0.0):
        if not text.strip(): raise CloudError('Cannot narrate empty text.',400)
        if len(text.encode('utf-8')) >= 4800:
            raise CloudError('Audio segment exceeds the Google synthesis request limit.',400)
        config={'audioEncoding':'MP3'}
        # Chirp 3 HD cannot use speakingRate or pitch in v1 API.
        if 'Chirp3-HD' not in voice:
            config['speakingRate']=float(speed)
            config['pitch']=float(pitch)
        payload={'input':{'text':text},'voice':{'name':voice,'languageCode':language},'audioConfig':config}
        data=await self.request('POST','https://texttospeech.googleapis.com/v1/text:synthesize',payload=payload,timeout=65)
        if not data.get('audioContent'): raise CloudError('Google returned no audio.',502)
        return base64.b64decode(data['audioContent'])

    async def translate(self,text,target_language,source_language=None):
        if not text.strip(): return text
        payload={'q':text,'target':target_language.split('-')[0],'format':'text'}
        if source_language: payload['source']=source_language.split('-')[0]
        data=await self.request('POST','https://translation.googleapis.com/language/translate/v2',payload=payload)
        try:
            return html.unescape(data['data']['translations'][0]['translatedText'])
        except (KeyError,IndexError):
            raise CloudError('Google Translation returned an unexpected response.',502)

    async def recognize(self,audio_bytes,language='en-US',encoding='WEBM_OPUS',sample_rate=48000):
        if len(audio_bytes)>2_000_000: raise CloudError('Voice command recording exceeds 2 MB.',400)
        payload={'config':{'encoding':encoding,'sampleRateHertz':sample_rate,'languageCode':language,
                           'enableAutomaticPunctuation':True},
                 'audio':{'content':base64.b64encode(audio_bytes).decode()}}
        data=await self.request('POST','https://speech.googleapis.com/v1/speech:recognize',payload=payload,timeout=60)
        return ' '.join(r.get('alternatives',[{}])[0].get('transcript','') for r in data.get('results',[])).strip()

    async def ocr_pdf(self,raw):
        if not self.ocr_ready:
            raise CloudError('This is a scanned PDF. Configure a Google Cloud Document AI OCR processor to read it.',422)
        project=os.environ['GOOGLE_CLOUD_PROJECT']
        location=os.environ.get('GOOGLE_DOCUMENT_AI_LOCATION','us')
        processor=os.environ['GOOGLE_DOCUMENT_AI_PROCESSOR_ID']
        endpoint=f'https://{location}-documentai.googleapis.com/v1/projects/{project}/locations/{location}/processors/{processor}:process'
        payload={'rawDocument':{'content':base64.b64encode(raw).decode(),'mimeType':'application/pdf'}}
        data=await self.request('POST',endpoint,payload=payload,timeout=120)
        text=data.get('document',{}).get('text','')
        if not text.strip(): raise CloudError('Document AI found no readable text.',422)
        return text


google=GoogleCloud()
