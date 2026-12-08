"""Stanoklar shlyuzi uchun REST API (TZ 6).

Sxema: stanok → dasturiy ta'minot (Bodor CypCut / datchik kontrolleri) → shlyuz (sex tarmog'ida) → Odoo.

POST /metall/api/v1/machine/events
    Sarlavha: X-Metall-Token: <stanok API tokeni>
    Tana (JSON):
    {
      "machine": "BODOR-01",
      "events": [
        {"uid": "bodor-01-20261208-0815", "state": "work", "start": "2026-12-08T08:15:00Z",
         "end": "2026-12-08T09:40:00Z", "program": "K120_4mm.nc", "cut_time_sec": 4380,
         "parts": 96, "kg": 182.5, "kwh": 61.2, "gas_m3": 9.4, "order": "WH/MO/00012"},
        {"uid": "bodor-01-20261208-0940", "state": "down", "start": "2026-12-08T09:40:00Z",
         "reason": "NO_MATERIAL"}
      ]
    }
    Javob: {"ok": true, "created": 2, "duplicates": 0, "errors": []}

GET /metall/api/v1/machine/status   (X-Metall-Token) → stanokning joriy holati

Idempotentlik: (stanok, uid) noyob — shlyuz qayta yuborsa dublikat yaratilmaydi.
"""
import json
import logging
from datetime import datetime, timezone

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

STATES = {'work', 'idle', 'down', 'off'}


def _parse_dt(value):
    if not value:
        return None
    dt = datetime.fromisoformat(value.replace('Z', '+00:00'))
    if dt.tzinfo:
        dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _json(data, status=200):
    return request.make_response(json.dumps(data, ensure_ascii=False), status=status,
                                 headers=[('Content-Type', 'application/json; charset=utf-8')])


class MetallMachineApi(http.Controller):

    def _auth_machine(self):
        token = request.httprequest.headers.get('X-Metall-Token')
        if not token:
            return None
        return request.env['mrp.workcenter'].sudo().search([('metall_api_token', '=', token)], limit=1) or None

    @http.route('/metall/api/v1/machine/events', type='http', auth='none', methods=['POST'], csrf=False)
    def machine_events(self, **kw):
        wc = self._auth_machine()
        if not wc:
            return _json({'ok': False, 'error': 'invalid token'}, status=401)
        try:
            payload = json.loads(request.httprequest.get_data(as_text=True) or '{}')
        except ValueError:
            return _json({'ok': False, 'error': 'invalid json'}, status=400)
        if payload.get('machine') and wc.metall_external_code and payload['machine'] != wc.metall_external_code:
            return _json({'ok': False, 'error': 'machine code mismatch'}, status=403)

        Event = request.env['metall.machine.event'].sudo()
        Reason = request.env['metall.downtime.reason'].sudo()
        Production = request.env['mrp.production'].sudo()
        created, duplicates, errors = 0, 0, []
        source = 'api' if wc.metall_machine_type == 'bodor' else 'sensor'
        for ev in payload.get('events', []):
            try:
                uid = ev.get('uid')
                state = ev.get('state')
                if state not in STATES:
                    raise ValueError(f"unknown state {state}")
                if uid and Event.search_count([('workcenter_id', '=', wc.id), ('external_uid', '=', uid)]):
                    duplicates += 1
                    continue
                start = _parse_dt(ev.get('start'))
                end = _parse_dt(ev.get('end'))
                if state == 'off':
                    Event.search([('workcenter_id', '=', wc.id), ('date_end', '=', False)]).write(
                        {'date_end': start or datetime.utcnow()})
                    created += 1
                    continue
                reason = Reason.search([('code', '=', ev['reason'])], limit=1) if ev.get('reason') else Reason
                production = Production.search([('name', '=', ev['order'])], limit=1) if ev.get('order') else Production
                if state == 'work' and not production:
                    # buyurtmasiz ishlash — salt yurish
                    state = 'idle'
                if not end:
                    Event.search([('workcenter_id', '=', wc.id), ('date_end', '=', False)]).write(
                        {'date_end': start})
                Event.create({
                    'workcenter_id': wc.id,
                    'state': state,
                    'date_start': start or datetime.utcnow(),
                    'date_end': end,
                    'reason_id': reason.id or False,
                    'production_id': production.id or False,
                    'source': source,
                    'external_uid': uid,
                    'program_name': ev.get('program'),
                    'cut_time_hours': (ev.get('cut_time_sec') or 0) / 3600.0,
                    'parts_count': ev.get('parts') or 0,
                    'processed_kg': ev.get('kg') or 0.0,
                    'energy_kwh': ev.get('kwh') or 0.0,
                    'gas_m3': ev.get('gas_m3') or 0.0,
                    'operator_id': False,
                })
                created += 1
            except Exception as e:  # noqa: BLE001 — har bir hodisa alohida
                _logger.warning("Metall API: %s hodisasi qabul qilinmadi: %s", ev.get('uid'), e)
                errors.append({'uid': ev.get('uid'), 'error': str(e)})
        return _json({'ok': not errors, 'created': created, 'duplicates': duplicates, 'errors': errors})

    @http.route('/metall/api/v1/machine/status', type='http', auth='none', methods=['GET'], csrf=False)
    def machine_status(self, **kw):
        wc = self._auth_machine()
        if not wc:
            return _json({'ok': False, 'error': 'invalid token'}, status=401)
        return _json({
            'ok': True,
            'machine': wc.metall_external_code or wc.name,
            'state': wc.metall_state,
            'since': wc.metall_state_since and wc.metall_state_since.isoformat() + 'Z',
            'order': wc.metall_current_production_id.name or None,
            'utilization_30d': round(wc.metall_utilization, 1),
        })
