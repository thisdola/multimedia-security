from cryptography.hazmat.primitives.asymmetric import dh
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization import load_der_public_key
from cryptography.hazmat.primitives.serialization import Encoding,PublicFormat


class DH():
    def __init__(self):
        self.__g = 2
        self.__p = 23655560277314464226619676212758329093123755902275162377165556656407018949884478108852157120238956692560730593356156677495348607394439529671315837124469826767869644005310080643758064019453756537882464958611408605258384300683826619416189074611201222084715456568354827638243684257506448013767375341250292564417913967651873066563558555800690368198391317087360423260297222640722501595322331096309026375135048608200153935070606824703302598731896612085322264832083111396074165216144374191309825231700945420037752046736008372198136083286921241558806302262229447112826555248626158815640360741308740070054947013420147586163303
        self.params = dh.DHParameterNumbers(self.__p,self.__g).parameters()

    def generate_dh_key_pair(self):
        self.private_key = self.params.generate_private_key()
        self.public_key = self.private_key.public_key()
        return self.public_key.public_bytes(Encoding.DER,PublicFormat.SubjectPublicKeyInfo)

    def compute_shared_secret(self, peer_public_key:bytes, secret:bytes, transcript:bytes):
        peer = load_der_public_key(peer_public_key)
        if not isinstance(peer, dh.DHPublicKey):
            raise ValueError("peer did not send a DH public key")
        return HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=secret,
            info=b'handshake data' + transcript
        ).derive(self.private_key.exchange(peer))
