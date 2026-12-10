FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

RUN groupadd --gid 10001 bilheteria \
    && useradd --uid 10001 --gid bilheteria --create-home bilheteria
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY --chown=bilheteria:bilheteria . .
RUN mkdir -p staticfiles && chown bilheteria:bilheteria staticfiles

USER bilheteria
RUN python manage.py collectstatic --noinput
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", "--access-logfile", "-"]
