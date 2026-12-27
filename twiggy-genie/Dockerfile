FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 TWIGGY_DB=/state/twiggy.db
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 -m genie && mkdir /state && chown genie /state
COPY semantic.py commerce.py gateway.py invoice.py tools.py main.py genie.py ./
COPY data/ data/
COPY web/ web/
USER genie
EXPOSE 8000
CMD ["sh","-c","exec uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]
