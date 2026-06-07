#!/bin/bash
set -e

echo "Installing dependencies to user environment..."
python3 -m pip install -r requirements.txt --break-system-packages
python3 -m pip install pytest locust pybloom-live redis prometheus-client --break-system-packages

echo "Running unit and integration tests..."
python3 -m pytest test_unit.py test_state_backend.py -v

# Skipping test_acceptance_live.py initially as it requires the server to be running.
echo "Tests completed successfully."
