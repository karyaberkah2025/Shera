from __future__ import annotations
import json, hashlib
from pathlib import Path

class ProofCache:
    def __init__(self,root=".shera/cache"):
        self.root=Path(root); self.root.mkdir(parents=True,exist_ok=True); self.path=self.root/"proofs.json"
        try: self.data=json.loads(self.path.read_text())
        except (FileNotFoundError,json.JSONDecodeError): self.data={}
    @staticmethod
    def key(essence,tier,solver="z3",spec="0.1.0",options=None):
        payload=json.dumps({"essence":essence,"tier":tier,"solver":solver,"spec":spec,"options":options or {}},sort_keys=True,separators=(",",":"))
        return hashlib.sha3_256(payload.encode()).hexdigest()
    def get(self,key): return self.data.get(key)
    def put(self,key,value): self.data[key]=value; self.flush()
    def flush(self):
        tmp=self.path.with_suffix(".tmp"); tmp.write_text(json.dumps(self.data,indent=2,sort_keys=True)); tmp.replace(self.path)
