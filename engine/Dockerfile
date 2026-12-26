FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV PYTHONPATH=.

# Run unprivileged; state/output dirs must be writable by this user.
RUN useradd --create-home s3ntinel && chown -R s3ntinel:s3ntinel /app
USER s3ntinel

# Run as the health-serving entrypoint (audit B4): worker + HTTP health
# server on $PORT. The bare worker module binds no port.
CMD ["python", "render_entry.py"]
