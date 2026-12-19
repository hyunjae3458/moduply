"""Low-frequency synthetic traffic on the isolated EC2 host only."""
import asyncio
import json
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import websockets

BASE = "http://127.0.0.1:8080/api"
CONTENT = "00000000-0000-4000-8000-000000000001"
DEST = "/sub/contents/" + CONTENT + "/watch"


def request(path, data=None, token=None, form=False):
    req = Request(BASE + path, headers={"User-Agent": "moduply-lab-synthetic"})
    if data:
        req.data = (urlencode(data) if form else json.dumps(data)).encode()
        if not form:
            req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with urlopen(req, timeout=10) as response:
        return json.load(response)


def login(name, password):
    email = name + "@lab.invalid"
    credentials = {"username": email, "password": password}
    try:
        return request("/auth/sign-in", credentials, form=True)
    except HTTPError as error:
        if error.code != 401:
            raise
    request("/users", {"email": email, "name": name, "password": password})
    return request("/auth/sign-in", credentials, form=True)


async def frame(ws):
    while True:
        raw = await ws.recv()
        text = (raw.decode() if isinstance(raw, bytes) else raw).strip("\n\r\0")
        if text:
            if text.startswith("ERROR"):
                raise RuntimeError("STOMP ERROR")
            return text


async def subscribe(ws, token):
    await ws.send("CONNECT\naccept-version:1.2\nhost:localhost\nAuthorization:Bearer "
                  + token + "\n\n\0")
    if not (await frame(ws)).startswith("CONNECTED"):
        raise RuntimeError("STOMP CONNECT failed")
    await ws.send("SUBSCRIBE\nid:lab\ndestination:" + DEST + "\n\n\0")


async def expect(ws, user, event, count):
    while True:
        payload = json.loads((await frame(ws)).split("\n\n", 1)[1])
        if payload["watchingSession"]["watcher"]["userId"] == user:
            if payload["type"] != event or payload["watcherCount"] != count:
                raise RuntimeError("Unexpected session change for " + event)
            return


async def watch(a, b):
    def connect():
        return websockets.connect("ws://127.0.0.1:8080/ws/websocket",
                                  origin="http://localhost:8080", close_timeout=2)
    async with connect() as observer:
        await subscribe(observer, a["accessToken"])
        await asyncio.sleep(1)
        async with connect() as guest:
            await subscribe(guest, b["accessToken"])
            await expect(observer, b["userDto"]["id"], "JOIN", 2)
            await guest.send("UNSUBSCRIBE\nid:lab\n\n\0")
            await expect(observer, b["userDto"]["id"], "LEAVE", 1)
        await observer.send("UNSUBSCRIBE\nid:lab\n\n\0")


async def main():
    password = dict(line.split("=", 1) for line in Path(".env").read_text().splitlines())["TEST_PASSWORD"]
    a, b = [login(name, password) for name in ("labwatch1", "labwatch2")]
    for path in ("/contents", "/playlists"):
        request(path + "?limit=20&sortBy=createdAt&sortDirection=DESCENDING", token=a["accessToken"])
    request("/contents/" + CONTENT, token=a["accessToken"])
    await asyncio.wait_for(watch(a, b), timeout=25)
    print("Synthetic API and watch JOIN/LEAVE passed")


if __name__ == "__main__":
    asyncio.run(main())
