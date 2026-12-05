PYTHON ?= python3

.PHONY: help test run vcs simv clean status status-watch

help:
	@echo "Targets: test, run, vcs, simv, clean, status, status-watch"
	@echo "Override PYTHON=path/to/python if python3 is not on PATH."

test:
	$(PYTHON) -m unittest discover -s tests -v

status:
	$(PYTHON) scripts/update_status.py

status-watch:
	$(PYTHON) scripts/update_status.py --watch

run:
	$(PYTHON) -m svstudio run -f examples/files.f -s tb --stats

vcs:
	$(PYTHON) -m svstudio vcs -f examples/files.f -s tb -o simv

simv:
	$(PYTHON) -m svstudio simv --stats

clean:
	rm -f simv simv.cmd simv.svstudio.json *.vcd *.log
	rm -rf build dist *.egg-info
