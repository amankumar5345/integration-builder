FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd -m builder && chown -R builder /app
USER builder
ENV HOST=0.0.0.0
EXPOSE 8800
CMD ["bash", "run_demo.sh"]
