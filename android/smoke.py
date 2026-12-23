import sherpa_onnx as s, numpy as np, os
os.chdir("check")
k="pack0/"
a="pack1/tiny.en-"
t=s.OfflineTts(s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(kokoro=s.OfflineTtsKokoroModelConfig(model=k+"model.onnx",voices=k+"voices.bin",tokens=k+"tokens.txt",data_dir=k+"espeak-ng-data"),num_threads=3)))
print(t.num_speakers,t.sample_rate)
r=s.OfflineRecognizer.from_whisper(encoder=a+'encoder.int8.onnx',decoder=a+'decoder.int8.onnx',tokens=a+'tokens.txt',num_threads=2)
for voice in (0,1,4):
 y=t.generate("Go to chapter five.",sid=voice,speed=1)
 stream=r.create_stream()
 stream.accept_waveform(y.sample_rate,np.array(y.samples,dtype=np.float32))
 r.decode_stream(stream)
 print(voice,len(y.samples),stream.result.text)
 assert 'chapter' in stream.result.text.lower()
