"""Release validation helpers. This module never changes a version or publishes."""
import hashlib,json,os,re,subprocess
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request,HTTPRedirectHandler,build_opener
from urllib.parse import urlparse
from update_manifest import CERTIFICATE_SHA256,MAX_APK_SIZE,PACKAGE,unique_object,verify_envelope

HERE=Path(__file__).resolve().parent
BASELINE_CODE=40
TAG_PATTERN=re.compile(r'v(\d{1,3}\.\d{1,3}\.\d{1,3})\+([1-9][0-9]{0,9})')

def parse_tag(tag):
    match=TAG_PATTERN.fullmatch(tag)
    if not match or not 1<=int(match[2])<=2100000000:raise ValueError('Tag must be vX.Y.Z+VERSION_CODE.')
    return match[1],int(match[2])

def file_sha256(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as file:
        for chunk in iter(lambda:file.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()

def command(arguments):
    result=subprocess.run([str(value) for value in arguments],capture_output=True,text=True,encoding='utf-8',errors='replace')
    if result.returncode:raise ValueError('Release verification tool failed: '+Path(str(arguments[0])).name)
    return result.stdout

def parse_apk_info(badging,signing):
    line=next((value for value in badging.splitlines() if value.startswith('package: ')),'')
    values=dict(re.findall(r"([A-Za-z]+)='([^']*)'",line))
    sdk=re.search(r"^(?:minSdkVersion|sdkVersion):'([0-9]+)'",badging,re.MULTILINE)
    signers=re.findall(r'^Signer #[0-9]+ certificate SHA-256 digest: ([a-fA-F0-9]{64})$',signing,re.MULTILINE)
    if values.get('name')!=PACKAGE:raise ValueError('APK package name does not match Sıra Cepte.')
    if len(signers)!=1 or signers[0].lower()!=CERTIFICATE_SHA256:raise ValueError('APK signer does not match the pinned release certificate.')
    try:code=int(values['versionCode']);minimum=int(sdk[1])
    except (KeyError,ValueError,TypeError):raise ValueError('APK version/minimum SDK could not be read.') from None
    version=values.get('versionName','')
    if not re.fullmatch(r'\d{1,3}\.\d{1,3}\.\d{1,3}',version) or not 1<=code<=2100000000 or not 26<=minimum<=100:raise ValueError('APK version/minimum SDK is invalid.')
    return {'packageName':PACKAGE,'versionName':version,'versionCode':code,'minSdk':minimum}

def inspect_apk(apk,sdk,java='java',build_tools='36.0.0'):
    apk=Path(apk).resolve();tools=Path(sdk).resolve()/'build-tools'/build_tools
    if not apk.is_file() or not 1<=apk.stat().st_size<=MAX_APK_SIZE:raise ValueError('APK missing or exceeds 200 MB.')
    aapt=tools/('aapt2.exe' if os.name=='nt' else 'aapt2');jar=tools/'lib/apksigner.jar'
    if not aapt.is_file() or not jar.is_file():raise ValueError('Install Android build-tools '+build_tools+'.')
    signing=command([java,'-jar',jar,'verify','--print-certs',apk]);badging=command([aapt,'dump','badging',apk])
    return parse_apk_info(badging,signing)

def verify_artifacts(folder,sdk,java='java',expected_tag=None,minimum_code=BASELINE_CODE):
    folder=Path(folder);metadata=folder/'release.json';apk=folder/'SiraCepte.apk'
    if not metadata.is_file() or metadata.stat().st_size>32768:raise ValueError('Release envelope missing or oversized.')
    data=verify_envelope(json.loads(metadata.read_text(encoding='utf-8'),object_pairs_hook=unique_object),(HERE/'release-certificate.pem').read_bytes())
    if expected_tag and data['tag']!=expected_tag:raise ValueError('Requested tag does not match the signed release.')
    if data['versionCode']<=minimum_code:raise ValueError('Release code must be greater than the current published code.')
    if not apk.is_file() or apk.stat().st_size!=data['apk']['size'] or file_sha256(apk)!=data['apk']['sha256']:raise ValueError('APK size/checksum differs from the signed release.')
    info=inspect_apk(apk,sdk,java)
    if any(info[key]!=data[key] for key in ('packageName','versionName','versionCode','minSdk')):raise ValueError('APK metadata differs from the signed release.')
    expected=data['apk']['sha256']+'  SiraCepte.apk\n'+file_sha256(metadata)+'  release.json\n'
    if not (folder/'SHA256SUMS.txt').is_file() or (folder/'SHA256SUMS.txt').read_text(encoding='ascii')!=expected:raise ValueError('SHA256SUMS.txt is inconsistent.')
    return data

def repository_name(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}',value) or value.split('/')[-1] in ('.','..'):raise ValueError('Repository must be OWNER/REPOSITORY.')
    return value

class GitHubError(ValueError):
    def __init__(self,status):self.status=status;super().__init__('GitHub API request failed (HTTP '+str(status)+').')

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None

class GitHub:
    def __init__(self,repository,token):
        self.repository=repository_name(repository)
        if not token:raise ValueError('GH_TOKEN must be supplied through the environment.')
        self.token=token;self.base='https://api.github.com/repos/'+self.repository

    def request(self,method,url,body=None,content_type='application/json',limit=2_000_000):
        parsed=urlparse(url)
        if parsed.scheme!='https' or parsed.hostname not in ('api.github.com','uploads.github.com') or parsed.username or parsed.password or parsed.port not in (None,443):raise ValueError('Untrusted GitHub API address.')
        request=Request(url,data=body,method=method,headers={'Authorization':'Bearer '+self.token,'Accept':'application/vnd.github+json','Content-Type':content_type,'X-GitHub-Api-Version':'2022-11-28','User-Agent':'SiraCepte-Release-Tools/1'})
        try:
            with build_opener(NoRedirect()).open(request,timeout=90) as response:
                value=response.read(limit+1)
                if len(value)>limit:raise ValueError('GitHub API response exceeds limit.')
                return json.loads(value)
        except HTTPError as error:raise GitHubError(error.code) from None

    def json(self,method,path,data=None):
        return self.request(method,self.base+path,None if data is None else json.dumps(data,separators=(',',':')).encode())

    def draft_for_tag(self,tag):
        parse_tag(tag);matches=[]
        for page in range(1,11):
            releases=self.json('GET',f'/releases?per_page=100&page={page}')
            if not isinstance(releases,list):raise ValueError('Invalid release response.')
            matches.extend(item for item in releases if item.get('tag_name')==tag)
            if len(releases)<100:break
        else:raise ValueError('Release history exceeds safe lookup limit.')
        if len(matches)!=1 or matches[0].get('draft') is not True or matches[0].get('prerelease') is not False:raise ValueError('A unique unpublished stable draft is required.')
        return matches[0]

def download_asset(api,asset,destination,limit):
    if type(asset.get('id')) is not int or asset['id']<=0:raise ValueError('Invalid GitHub asset ID.')
    url=api.base+'/releases/assets/'+str(asset['id'])
    for _ in range(5):
        parsed=urlparse(url)
        if parsed.scheme!='https' or parsed.hostname not in ('api.github.com','github.com','release-assets.githubusercontent.com','objects.githubusercontent.com') or parsed.port not in (None,443) or parsed.username or parsed.password:raise ValueError('Untrusted asset redirect.')
        headers={'Accept':'application/octet-stream','User-Agent':'SiraCepte-Release-Tools/1','X-GitHub-Api-Version':'2022-11-28'}
        if parsed.hostname=='api.github.com':headers['Authorization']='Bearer '+api.token
        try:response=build_opener(NoRedirect()).open(Request(url,headers=headers),timeout=60)
        except HTTPError as error:
            if error.code in (301,302,303,307,308):url=error.headers.get('Location','');continue
            raise GitHubError(error.code) from None
        size=0
        with response,Path(destination).open('xb') as output:
            while chunk:=response.read(1024*1024):
                size+=len(chunk)
                if size>limit:raise ValueError('GitHub asset exceeds limit.')
                output.write(chunk)
        if size!=asset.get('size'):raise ValueError('GitHub asset length mismatch.')
        if asset.get('digest') and asset['digest']!='sha256:'+file_sha256(destination):raise ValueError('GitHub asset digest mismatch.')
        return
    raise ValueError('Too many asset redirects.')
