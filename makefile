VENV = venv_dev
PYTHON = $(VENV)/bin/python3
PIP = $(VENV)/bin/pip

run: $(VENV)/bin/activate
	$(PYTHON) -m src.main $(filter-out $@, $(MAKECMDGOALS))

%:
	@:

test:
	$(PYTHON) -m unittest discover tests -v

serve:
	$(PYTHON) -m frontend.app

$(VENV)/bin/activate: requirements.txt
	python3 -m venv $(VENV)
	$(PIP) install -r requirements.txt
