"""Run a fixed, read-only probe on one or more paired Codex hosts."""
import argparse
import asyncio
import json
import os
import tempfile


async def probe(host, local, binary, execute):
    with tempfile.TemporaryDirectory() as root:
        if local:
            argv = ["codex", "app-server", "--listen", "stdio://"]
            env = {"HOME": root, "CODEX_HOME": root, "PATH": os.environ["PATH"]}
        else:
            argv, env = [binary, "broker"], None
        proc = await asyncio.create_subprocess_exec(
            *argv, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, env=env, limit=2**20,
            cwd=root if local else None)

        async def send(frame):
            proc.stdin.write(json.dumps(frame).encode() + b"\n")
            await proc.stdin.drain()

        async def request(frame):
            await send(frame)
            while True:
                line = await proc.stdout.readline()
                if not line:
                    raise RuntimeError("connection closed")
                reply = json.loads(line)
                if "method" in reply and "id" in reply:
                    raise RuntimeError("unexpected server request")
                if reply.get("id") == frame["id"]:
                    if "error" in reply or reply.get("type") == "error":
                        raise RuntimeError("request rejected")
                    return reply
        try:
            async with asyncio.timeout(45):
                if not local:
                    hello = await request(dict(version=1,id=1,type="handshake",
                                               minimumVersion=1,maximumVersion=1))
                    if hello.get("type") != "handshake" or hello.get("version") != 1:
                        raise RuntimeError("bad handshake")
                    ready = await request(dict(version=1,id=2,type="open_app_server",
                                               environmentId=host))
                    if ready.get("type") != "ready" or ready.get("environmentId") != host:
                        raise RuntimeError("host mismatch")
                init = await request(dict(id=3,method="initialize",params={
                    "clientInfo":{"name":"rcodex_probe","version":"0.1.0"}}))
                if "result" not in init:
                    raise RuntimeError("initialization failed")
                await send({"method":"initialized"})
                if local and init["result"].get("codexHome") != root:
                    raise RuntimeError("local instance mismatch")
                listing = await request(dict(id=5,method="thread/list",params={"limit":1}))
                if not isinstance(listing["result"]["data"],list):
                    raise RuntimeError("thread list failed")
                if not execute:
                    return "ok"
                reply = await request(dict(id=4,method="command/exec",params={
                    "command":["/usr/bin/printf","rcodex-ok"], "timeoutMs":5000}))
                result = reply["result"]
                if result.get("exitCode") != 0 or result.get("stdout") != "rcodex-ok":
                    raise RuntimeError("probe failed")
                return "ok"
        finally:
            proc.stdin.close()
            try:
                await asyncio.wait_for(proc.wait(), 2)
            except TimeoutError:
                proc.kill()
                await proc.wait()


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--local-test", action="store_true", help="two isolated local Codex processes")
    parser.add_argument("--exec-test",action="store_true",help="also require a fixed printf command")
    parser.add_argument("--binary", default="rcodex")
    parser.add_argument("hosts", nargs="*")
    args = parser.parse_args()
    if args.local_test == bool(args.hosts) or len(args.hosts) != len(set(args.hosts)):
        parser.error("choose --local-test or distinct environment IDs")
    hosts = args.hosts or ["local-1","local-2"]
    results = await asyncio.gather(*(probe(h,args.local_test,args.binary,args.exec_test) for h in hosts),
                                   return_exceptions=True)
    for h, result in zip(hosts,results):
        print(json.dumps({"host":h,"status":result if result=="ok" else type(result).__name__,
                          "exec":args.exec_test,"mode":"local" if args.local_test else "broker"}))
    return int(any(r != "ok" for r in results))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
