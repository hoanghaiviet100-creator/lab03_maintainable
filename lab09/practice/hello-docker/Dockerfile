# Lab 9 warm-up: package the Lab 4 hello API as a container image.
# Fill in the four TODO lines (D1-D4), then:
#   docker build -t hello-api:1.0 .
#   docker run --rm -p 8000:8000 hello-api:1.0
#   open http://localhost:8000/docs

# D1: start from an official, small Python image
FROM python:3.12-slim

WORKDIR /app

# D2: copy the dependency list and install it (this layer is cached until requirements.txt changes)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# D3: copy the code
COPY hello_api.py .

EXPOSE 8000
# D4: start the server; 0.0.0.0 means "accept connections from outside the container"
CMD ["uvicorn", "hello_api:app", "--host", "0.0.0.0", "--port", "8000"]
