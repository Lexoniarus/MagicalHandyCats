"""Validate finite commands, persist result identity and expose filtered reads."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from ..application.room_contracts import ROOM_COMMANDS, json_value
from ..application.storage_contracts import StorageError
from ..host.contracts import PendingSaveError, UncertainOperationError
from ..host.session import CatSession
from .validation import validate_arguments

COMMANDS = ROOM_COMMANDS | frozenset({
    "bowl_stock",
    "bowl_water",
    "station_start",
    "station_cancel",
    "play_start",
    "play_unit_complete",
    "game_wake",
    "game_resume",
    "frontend_activity",
    "room_recover",
    "room_variant",
    "item_inspected",
    "item_consume",
    "item_put_down",
    "dialogue_ack",
    "save",
    "retry_save",
    "close",
    "reconcile",
    "absence_ack",
    "object_feedback_ack",
    "motion_ready",
    "motion_presented",
})
READS = frozenset({"snapshot", "forecast", "reconcile"})
STREAMS = frozenset({"tick", "object_drag_move", "frontend_activity"})


class BrowserEndpoint:
    def __init__(self, session: CatSession, release_network: Any = None) -> None:
        self.session = session
        session.configure_presentation()
        self.release_network = release_network

    def after_flush(self) -> None:
        """Provider requests start only after their reservation reaches IDBFS."""
        if self.release_network is not None:
            self.release_network()

    def dispatch_json(self, message: str) -> str:
        request_id = ""
        started = False
        reply: dict[str, Any]
        try:
            if len(message) > 65536:
                raise ValueError("Die Aktionsnachricht ist zu groß.")
            request = json.loads(message)
            if (
                not isinstance(request, dict)
                or request.get("protocol") != "cat-room/v1"
            ):
                raise ValueError("Unpassendes Katzen-Protokoll.")
            request_id = request.get("requestId", "")
            installation = request.get("installationId", "")
            if any(
                not isinstance(key, str) or not 1 <= len(key) <= 128 or ":" in key
                for key in (request_id, installation)
            ):
                raise ValueError("Unpassende Aktionskennung.")
            name, args = request.get("name"), request.get("args", {})
            if (
                not isinstance(name, str)
                or name not in COMMANDS
                or not isinstance(args, dict)
            ):
                raise ValueError("Unbekannte Katzen-Aktion.")
            validate_arguments(name, args)
            if "actor_id" in request and not isinstance(request["actor_id"], str):
                raise ValueError("Die Aktion benötigt eine gültige Katzenkennung.")
            self.session.cat.require_actor(request.get("actor_id"))
            # Also rejects nonfinite numbers before they reach typed owners.
            command = {"name": name, "args": args}
            if "actor_id" in request:
                command["actor_id"] = request["actor_id"]
            canonical = json.dumps(command, sort_keys=True, allow_nan=False)
            digest = hashlib.sha256(canonical.encode()).hexdigest()
            key = f"{installation}:{request_id}"
            if name == "retry_save":
                result = self.session.retry_operation()
            elif name == "reconcile":
                record = self.session.operation_record(str(args.get("key", "")))
                if record is None or record["phase"] != "complete":
                    reply = self._reply(
                        request_id,
                        False,
                        "uncertain",
                        None,
                        "Der letzte Vorgang ist nicht sicher bestätigt. "
                        "Der gespeicherte Stand wurde geladen.",
                    )
                    return self._encode(reply)
                result = record["result"]
            elif name in READS:
                result = self.session.execute_browser(name, args)
            else:
                previous = self.session.begin_operation(
                    key, digest, name, retained=name not in STREAMS
                )
                if previous is not None:
                    outcome = "ok" if previous["phase"] == "complete" else "uncertain"
                    return self._encode(
                        self._reply(
                            request_id,
                            outcome == "ok",
                            outcome,
                            previous.get("result"),
                            None
                            if outcome == "ok"
                            else "Bitte den gespeicherten Stand prüfen.",
                        )
                    )
                started = True
                result = self.session.execute_browser(name, args)
                result = self.session.finish_operation(result)
            reply = self._reply(request_id, True, "ok", result)
        except (StorageError, PendingSaveError) as error:
            reply = self._reply(
                request_id, False, "persistence_pending", None, str(error)
            )
        except UncertainOperationError as error:
            reply = self._reply(request_id, False, "uncertain", None, str(error))
        except (ValueError, KeyError, TypeError, RuntimeError) as error:
            outcome = self.session.fail_operation() if started else "rejected"
            reply = self._reply(request_id, False, outcome, None, str(error))
        except Exception:
            outcome = self.session.fail_operation() if started else "rejected"
            reply = self._reply(
                request_id,
                False,
                outcome,
                None,
                "Die Aktion konnte nicht sicher abgeschlossen werden.",
            )
        return self._encode(reply)

    def _reply(
        self,
        request_id: str,
        ok: bool,
        outcome: str,
        result: Any,
        error: str | None = None,
    ) -> dict[str, Any]:
        return {
            "protocol": "cat-room/v1",
            "requestId": request_id,
            "ok": ok,
            "outcome": outcome,
            "result": json_value(result),
            "snapshot": self.session.public_projection(),
            "error": error,
        }

    @staticmethod
    def _encode(reply: dict[str, Any]) -> str:
        return json.dumps(reply, ensure_ascii=False, allow_nan=False)
