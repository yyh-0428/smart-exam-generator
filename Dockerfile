FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Initialize DB and load sample data
RUN python -c "from app import init_db; init_db()" && \
    python expand_math.py && \
    python expand_science.py

EXPOSE 5005

CMD ["python", "app.py"]
