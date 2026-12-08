"""Bodor shlyuzi (gateway) namunasi — sex tarmog'idagi mini-kompyuterda ishlaydi.

Stanok dasturidan (Bodor CypCut / BodorThinker API) holatni o'qiydi va Odoo'ga yuboradi.
Haqiqiy API maydonlari pilot sinovda aniqlashtiriladi; bu yerda — tuzilma namunasi.

Ishga tushirish:
    python bodor_gateway_example.py --odoo http://odoo.local:8022 --token <TOKEN> --machine BODOR-01
"""
import argparse
import json
import time
import urllib.request
from datetime import datetime, timezone


def read_bodor_state():
    """Bodor API'dan joriy holatni o'qish (namuna). Haqiqiy integratsiyada HTTP/Modbus so'rov bo'ladi."""
    return {"state": "work", "program": "K120_4mm.nc", "order": "WH/MO/00012", "parts": 12, "kg": 22.6}


def push(odoo, token, machine, events):
    req = urllib.request.Request(
        f"{odoo}/metall/api/v1/machine/events",
        data=json.dumps({"machine": machine, "events": events}).encode(),
        headers={"Content-Type": "application/json", "X-Metall-Token": token},
        method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--odoo', required=True)
    ap.add_argument('--token', required=True)
    ap.add_argument('--machine', required=True)
    ap.add_argument('--interval', type=int, default=60)
    args = ap.parse_args()
    last_state = None
    while True:
        st = read_bodor_state()
        if st["state"] != last_state:
            now = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
            ev = dict(st, uid=f"{args.machine}-{now}", start=now)
            print(push(args.odoo, args.token, args.machine, [ev]))
            last_state = st["state"]
        time.sleep(args.interval)


if __name__ == '__main__':
    main()
