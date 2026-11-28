[supervisord]
nodaemon=true
logfile=/dev/null
loglevel=info

; Control API on a unix socket owned by the portalcrane user (the backend
; stops the registry for garbage collection and reads process states)
[unix_http_server]
file=/run/supervisor/supervisor.sock
chmod=0700
chown=portalcrane:portalcrane

[rpcinterface:supervisor]
supervisor.rpcinterface_factory = supervisor.rpcinterface:make_main_rpcinterface

[supervisorctl]
serverurl=unix:///run/supervisor/supervisor.sock

; Registry — permanent background service
[program:registry]
command=/usr/local/bin/registry serve /etc/registry/config.yml
user=portalcrane
autostart=true
autorestart=true
autorestart_delay=2
startretries=3
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0
environment=HOME="/home/portalcrane",OTEL_TRACES_EXPORTER="none",OTEL_METRICS_EXPORTER="none",OTEL_LOGS_EXPORTER="none"

; Trivy server — persistent HTTP API on localhost:4954
; Disabled by setting TRIVY_ENABLED=false on the container (autostart resolved by entrypoint).
[program:trivy-server]
command=/usr/local/bin/trivy server --listen 127.0.0.1:4954 --cache-dir ${DATA_DIR}/cache/trivy
user=portalcrane
environment=HOME="/home/portalcrane"
autostart=${TRIVY_AUTOSTART}
autorestart=${TRIVY_AUTOSTART}
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0

; Portalcrane FastAPI backend
[program:portalcrane]
command=uvicorn backend.app.main:app --host 0.0.0.0  --port 8000 --ssl-keyfile=${PRIVATE_KEY} --ssl-certfile=${PUBLIC_KEY}
directory=/app
user=portalcrane
environment=HOME="/home/portalcrane"
autostart=true
autorestart=true
stdout_logfile=/dev/stdout
stdout_logfile_maxbytes=0
stderr_logfile=/dev/stderr
stderr_logfile_maxbytes=0
