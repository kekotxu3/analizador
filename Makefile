PY ?= python3

.PHONY: install install-user uninstall run demo test clean

install:
	./install.sh

install-user:
	./install.sh --user

uninstall:
	$(PY) -m pip uninstall -y analizador-wifi || true

run:
	$(PY) -m analizador

demo:
	$(PY) -m analizador --demo

test:
	$(PY) tests/run_tests.py
	$(PY) tests/tui_integration_test.py

clean:
	rm -rf build dist *.egg-info src/*.egg-info src/analizador/__pycache__ tests/__pycache__
