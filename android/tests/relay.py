"""Run from android after building, with SDK pointing at the extracted platform."""
import socket, subprocess, sys, time, os
sys.path.insert(0,'../VoxLeaf')
from voxleaf.presence import Relay
jar = os.environ['ANDROID_JAR']
cp = 'out/classes:deps/json.jar:' + jar
subprocess.run(['java','-jar','deps/ecj.jar','-source','1.8','-target','1.8','-proc:none','-classpath',cp,
                '-d','check','tests/PresencePacket.java'], check=True)
relay = Relay()
key = '00'*16
assert relay.poll(key) is None
packet = subprocess.check_output(['java','-cp','check:'+cp,'org.voxleaf.pocket.PresencePacket'])
with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as connection:
    connection.sendto(packet, ('127.0.0.1', 18766))
    time.sleep(.05)
    assert relay.poll(key)['title']=='Leaves'
    relay.until = 0
    connection.sendto(packet, ('127.0.0.1', 18766))
    time.sleep(.05)
    assert relay.poll(key) is None
relay.close()
print('Android to desktop relay passed')
