"""Release signature/schema verification shared by local tools and the future updater."""
import base64,json,re
from cryptography import x509
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding,rsa

PACKAGE='com.siracepte.sira_cepte'
CERTIFICATE_SHA256='b419a84e9414f49cc9270e91fea4a46f9c1eb731600356e51fc2a1d0042fb49c'
MAX_APK_SIZE=200_000_000

def unique_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:raise ValueError('Duplicate manifest key.')
        result[key]=value
    return result

def base64_bytes(value,limit):
    if not isinstance(value,str) or len(value)>limit:raise ValueError('Invalid release encoding.')
    try:raw=base64.b64decode(value,validate=True)
    except (ValueError,TypeError):raise ValueError('Invalid release encoding.') from None
    if base64.b64encode(raw).decode('ascii')!=value:raise ValueError('Noncanonical release encoding.')
    return raw

def verify_envelope(envelope,certificate,expected_fingerprint=CERTIFICATE_SHA256):
    if not isinstance(envelope,dict) or set(envelope)!={'algorithm','payload','signature'} or envelope['algorithm']!='RS256':raise ValueError('Unsupported release signature.')
    payload=base64_bytes(envelope['payload'],24000);signature=base64_bytes(envelope['signature'],2048)
    if len(payload)>16384:raise ValueError('Manifest too large.')
    cert=x509.load_pem_x509_certificate(certificate)
    if cert.fingerprint(hashes.SHA256()).hex()!=expected_fingerprint:raise ValueError('Untrusted release certificate.')
    key=cert.public_key()
    if not isinstance(key,rsa.RSAPublicKey) or key.key_size<2048:raise ValueError('Unsupported release key.')
    try:key.verify(signature,payload,padding.PKCS1v15(),hashes.SHA256())
    except InvalidSignature:raise ValueError('Release signature could not be verified.') from None
    try:data=json.loads(payload.decode('utf-8'),object_pairs_hook=unique_object)
    except (UnicodeError,json.JSONDecodeError):raise ValueError('Invalid release payload.') from None
    if not isinstance(data,dict) or type(data.get('schema')) is not int or data['schema']!=1 or data.get('packageName')!=PACKAGE:raise ValueError('Wrong release package/schema.')
    version=data.get('versionName');code=data.get('versionCode');sdk=data.get('minSdk')
    if not isinstance(version,str) or not re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}',version):raise ValueError('Invalid version name.')
    if type(code) is not int or not 1<=code<=2100000000:raise ValueError('Invalid version code.')
    if data.get('tag')!=f'v{version}+{code}':raise ValueError('Tag/version mismatch.')
    if type(sdk) is not int or not 26<=sdk<=100:raise ValueError('Invalid minimum Android version.')
    if not isinstance(data.get('notes'),str) or len(data['notes'])>8000:raise ValueError('Invalid release notes.')
    apk=data.get('apk')
    if not isinstance(apk,dict) or apk.get('name')!='SiraCepte.apk':raise ValueError('Invalid APK asset.')
    if type(apk.get('size')) is not int or not 1<=apk['size']<=MAX_APK_SIZE:raise ValueError('Invalid APK size.')
    if not isinstance(apk.get('sha256'),str) or not re.fullmatch('[a-f0-9]{64}',apk['sha256']):raise ValueError('Invalid APK checksum.')
    return data
