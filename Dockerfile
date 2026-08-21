# Merit Plus.
#
# LibreOffice is the point of this image. The COS generator turns a Word
# template into a PDF, and it does that through Microsoft Word on the machine
# these are written on today. There is no Word in a container, so without a
# second converter asking for a PDF here produces no PDF at all.
#
# The fonts matter as much as the converter. A certificate laid out in Verdana
# and rendered without it is re-flowed by the substitute, and a document that
# goes to a customer is not somewhere to find out which fonts the image has.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/tmp

RUN apt-get update && apt-get install --no-install-recommends -y \
        libreoffice-writer \
        fonts-liberation \
        fonts-dejavu-core \
        tzdata \
        curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Verdana is not redistributable, so it is not installed here. Liberation Sans
# is metric compatible with Arial and is what a missing Verdana falls back to;
# if a template must be Verdana, mount the licensed font into
# /usr/share/fonts/truetype/custom and run fc-cache.

# The container's clock decides what date goes on a certificate. Merit sends
# inspection times as epoch seconds and they are read in local time, so a
# container left on UTC turns an inspection at 22:00 Central into the following
# day -- a certificate issued one day out, with nothing to show for it.
#
# Set to the timezone certificates are produced in today, so moving to a server
# changes nothing about what they say. Override it if that changes.
ENV TZ=America/Chicago

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Where the app keeps what somebody configures in it: the certificate number
# codes and the templates they add. Mount a volume here, or a redeploy takes
# them back to the built-in defaults. See .env.example.
ENV DATA_DIR=/data
RUN mkdir -p /data /app/outputs

# Nothing written at runtime needs to outlive the visit that wrote it: the
# person downloads their document or it is filed into Merit, and Merit is the
# record from then on.
ENV TEMP_RETENTION_HOURS=6 \
    OUTPUT_RETENTION_HOURS=24 \
    JOB_CLEANUP_HOURS=12

# Railway injects PORT and expects the app to bind it. 8080 is only the
# fallback for running this image by hand.
ENV PORT=8080
EXPOSE 8080

# Warm LibreOffice's profile at build time. Its first run initialises one,
# which on a cold container makes the first certificate of the day take the
# best part of a minute.
RUN soffice --headless --norestore --convert-to pdf --outdir /tmp /dev/null \
    || true

HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT}/healthz" || exit 1

CMD ["python", "main.py"]
