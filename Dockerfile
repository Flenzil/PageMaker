FROM python:3.10-slim

WORKDIR /page_maker

# Installed before copying the code, so that code changes don't reinstall everything
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY src/ ./src

# Arguments given to `docker run` are passed on to the script
ENTRYPOINT ["python3", "-m", "src.main"]
