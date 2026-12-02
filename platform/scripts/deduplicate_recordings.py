"""Review offline detection cleanup. Run from the project root with PYTHONPATH=platform:. """

import argparse
import asyncio
import json
import re
from pathlib import Path

from app.core.database import async_session_maker, validate_database
from app.services.recording_history import apply_manifest, build_manifest


async def main(args):
    if not await validate_database():
        raise SystemExit("Install the required schema through init-db first")
    async with async_session_maker() as session:
        async with session.begin():
            if args.apply:
                expected = json.loads(args.apply.read_text())
                await apply_manifest(session, expected)
            else:
                attestations = json.loads(args.evidence.read_text()) if args.evidence else {}
                for mission_id, row in attestations.items():
                    if (
                        not isinstance(mission_id, str)
                        or not isinstance(row, dict)
                        or not re.fullmatch(r"[0-9a-f]{64}", str(row.get("sha256") or ""))
                        or not str(row.get("source") or "").strip()
                    ):
                        raise SystemExit("Every attestation needs a Mission ID, SHA-256 and evidence reference")
                manifest = await build_manifest(session, attestations)
                print(json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True))
    if args.apply:
        print("Reviewed recording cleanup committed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--evidence", type=Path, help="Reviewed Mission-to-source evidence JSON")
    actions.add_argument("--apply", type=Path, help="Apply the reviewed manifest if current facts still match")
    asyncio.run(main(parser.parse_args()))
