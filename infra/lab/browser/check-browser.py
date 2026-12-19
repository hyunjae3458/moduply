import sys,json,pathlib
from urllib.request import Request,urlopen
from urllib.parse import urlencode
base=sys.argv[1]
password=json.loads(pathlib.Path(__file__).with_name("accounts.json").read_text())["botgpt"]
def get(path,body=None,headers=None):
    req=Request(base+path,data=body,headers={"Origin":"https://agents.moduply.co.kr",**(headers or {})})
    with urlopen(req,timeout=10) as r:
        return json.load(r)
token=get("/api/auth/sign-in",urlencode(dict(username="botgpt@lab.invalid",password=password)).encode())["accessToken"]
result=get("/api/contents?limit=20&sortBy=createdAt&sortDirection=DESCENDING",headers={"Authorization":"Bearer "+token})
if not isinstance(result["data"],list): raise RuntimeError("invalid response")
print("Login and contents OK:",len(result["data"]))
