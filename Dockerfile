FROM python:3.13-slim
WORKDIR /app
COPY app.py sms.py index.html ./
ENV SMS_HOST=0.0.0.0 PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
EXPOSE 8080
CMD ["python", "app.py"]
