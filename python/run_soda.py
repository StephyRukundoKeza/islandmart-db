"""Run the Soda data quality checks on the live IslandMart Postgres; log warnings as alerts and exit with an error if any check fails."""

import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from soda.scan import Scan

ALERT_LOG = Path("logs/airflow_alerts.log")

load_dotenv()

scan = Scan()
scan.set_data_source_name("islandmart")
scan.add_configuration_yaml_file("soda/configuration.yml")
scan.add_sodacl_yaml_files("soda/checks")
exit_code = scan.execute()
print(scan.get_logs_text())

if scan.has_check_warns():
    ALERT_LOG.parent.mkdir(parents=True, exist_ok=True)
    with ALERT_LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} WARNING: soda checks warned\n{scan.get_checks_warn_or_fail_text()}\n")

sys.exit(exit_code)