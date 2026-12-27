"""Run the prospective evaluator hourly for up to 21 days on this computer."""

import json
import logging
import time
from datetime import datetime, timedelta, timezone

from src.aqi_prospective import DEFAULT_MODEL, DEFAULT_OUTPUT, record


def main():
    DEFAULT_OUTPUT.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(filename=DEFAULT_OUTPUT / 'runner.log', level=logging.INFO,
                        format='%(asctime)s %(levelname)s %(message)s')
    state = DEFAULT_OUTPUT / 'runner_window.json'
    if state.exists():
        end = datetime.fromisoformat(json.loads(state.read_text(encoding='utf-8'))['end'])
    else:
        end = datetime.now(timezone.utc) + timedelta(days=21)
        state.write_text(json.dumps({'end': end.isoformat()}), encoding='utf-8')
    while datetime.now(timezone.utc) < end:
        try:
            record(DEFAULT_MODEL, DEFAULT_OUTPUT, powershell=True)
            logging.info('Hourly recording completed')
        except Exception:
            logging.exception('Hourly recording failed')
        now = datetime.now(timezone.utc)
        next_hour = now.replace(minute=0, second=5, microsecond=0) + timedelta(hours=1)
        time.sleep(min((next_hour - now).total_seconds(), max(0, (end - now).total_seconds())))
    logging.info('Prospective collection window ended')


if __name__ == '__main__':
    main()
