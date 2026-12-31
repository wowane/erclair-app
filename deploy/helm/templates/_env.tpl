{{/* A value as text. Numbers of a values file are floats: toString would write 104857600 as 1.048576e+08. */}}
{{- define "erclair.string" -}}
{{- if kindIs "float64" . }}{{ toJson . }}{{ else }}{{ toString . }}{{ end -}}
{{- end }}

{{/* Variables that go in a service's ConfigMap: what the chart sets, then the service's `env`, which wins.
     Call with (dict "root" $ "component" "api"). Not `merge`, which would drop a false or 0 set by the user. */}}
{{- define "erclair.env" -}}
{{- $values := .root.Values -}}
{{- $env := include (printf "erclair.env.%s" .component) .root | fromYaml -}}
{{- $env = merge (include "erclair.env.bundled" . | fromYaml) $env -}}
{{- range $key, $value := (index $values .component).env -}}
{{- if ne (toString $value) "" -}}
{{- $_ := set $env $key (include "erclair.string" $value) -}}
{{- end -}}
{{- end -}}
{{- $required := dict
  "api" (list "API_PUBLIC_URL" "API_DATABASE_URL" "API_FTP_PUBLIC_HOST" "API_S3_ENDPOINT" "API_S3_PUBLIC_ENDPOINT" "API_SFTPGO_URL")
  "worker" (list "WORKER_DATABASE_URL" "WORKER_S3_ENDPOINT" "WORKER_SFTPGO_URL")
  "web" (list "WEB_API_URL")
  "sftpgo" (list "SFTPGO_FTPD__BINDINGS__0__FORCE_PASSIVE_IP" "SFTPGO_DATA_PROVIDER__HOST")
-}}
{{- range $key := get $required .component -}}
{{- if not (get $env $key) -}}
{{- fail (printf "%s.env.%s is required" $.component $key) -}}
{{- end -}}
{{- end -}}
{{- toYaml $env -}}
{{- end }}

{{/* The ConfigMap's part. The database URL goes in the Deployment: Kubernetes only replaces $(DB_PASSWORD) there. */}}
{{- define "erclair.configData" -}}
{{- omit (include "erclair.env" . | fromYaml) "API_DATABASE_URL" "WORKER_DATABASE_URL" | toYaml -}}
{{- end }}

{{/* Addresses of the PostgreSQL and SeaweedFS of this chart, when they are enabled */}}
{{- define "erclair.env.bundled" -}}
{{- $values := .root.Values -}}
{{- $env := dict -}}
{{- if $values.postgres.enabled -}}
{{- $host := $values.postgres.fullnameOverride -}}
{{- $address := printf "erclair:$(DB_PASSWORD)@%s:5432/erclair" $host -}}
{{- if eq .component "api" -}}
{{- $_ := set $env "API_DATABASE_URL" (printf "postgresql+psycopg://%s" $address) -}}
{{- else if eq .component "worker" -}}
{{- $_ := set $env "WORKER_DATABASE_URL" (printf "postgresql://%s" $address) -}}
{{- else if eq .component "sftpgo" -}}
{{- $_ := set $env "SFTPGO_DATA_PROVIDER__HOST" $host -}}
{{- end -}}
{{- end -}}
{{- if $values.seaweedfs.enabled -}}
{{- $endpoint := printf "http://%s-all-in-one:8333" $values.seaweedfs.fullnameOverride -}}
{{- if eq .component "api" -}}
{{- $_ := set $env "API_S3_ENDPOINT" $endpoint -}}
{{- with $values.seaweedfs.s3.ingress -}}
{{- if .enabled -}}
{{- $_ := set $env "API_S3_PUBLIC_ENDPOINT" (printf "%s://%s" (ternary "https" "http" $values.tls.enabled) (required "seaweedfs.s3.ingress.host is required" .host)) -}}
{{- end -}}
{{- end -}}
{{- else if eq .component "worker" -}}
{{- $_ := set $env "WORKER_S3_ENDPOINT" $endpoint -}}
{{- end -}}
{{- end -}}
{{- toYaml $env -}}
{{- end }}

{{/* Variables the chart sets because they follow its own objects (ports, Services, volumes) or because erclair relies
     on them */}}
{{- define "erclair.env.api" -}}
{{- /* Gunicorn writes its control socket there: the user of the pod has no home directory */}}
HOME: /tmp
API_METRICS_PORT: "9101"
API_COOKIE_SECURE: {{ .Values.tls.enabled | quote }}
{{- if .Values.sftpgo.enabled }}
API_SFTPGO_URL: http://{{ include "erclair.fullname" . }}-sftpgo:8080
{{- end }}
{{- end }}

{{- define "erclair.env.worker" -}}
WORKER_METRICS_PORT: "9102"
{{- if .Values.sftpgo.enabled }}
WORKER_SFTPGO_URL: http://{{ include "erclair.fullname" . }}-sftpgo:8080
{{- end }}
{{- end }}

{{- define "erclair.env.web" -}}
{{- end }}

{{- define "erclair.env.sftpgo" -}}
SFTPGO_DATA_PROVIDER__DRIVER: postgresql
SFTPGO_DATA_PROVIDER__CREATE_DEFAULT_ADMIN: "true"
SFTPGO_DATA_PROVIDER__TRACK_QUOTA: "1"
SFTPGO_COMMON__UPLOAD_MODE: "1"
SFTPGO_SFTPD__BINDINGS__0__PORT: "0"
SFTPGO_HTTPD__BINDINGS__0__ENABLE_WEB_CLIENT: "false"
SFTPGO_FTPD__BINDINGS__0__PORT: "2121"
SFTPGO_FTPD__PASSIVE_PORT_RANGE__START: {{ int .Values.sftpgo.ftpService.passivePorts.start | quote }}
SFTPGO_FTPD__PASSIVE_PORT_RANGE__END: {{ int .Values.sftpgo.ftpService.passivePorts.end | quote }}
SFTPGO_TELEMETRY__BIND_ADDRESS: 0.0.0.0
SFTPGO_TELEMETRY__BIND_PORT: "9103"
{{- if .Values.sftpgo.tls.secretName }}
SFTPGO_FTPD__CERTIFICATE_FILE: /etc/sftpgo/tls/tls.crt
SFTPGO_FTPD__CERTIFICATE_KEY_FILE: /etc/sftpgo/tls/tls.key
SFTPGO_FTPD__BINDINGS__0__TLS_MODE: {{ int .Values.sftpgo.tls.mode | quote }}
{{- end }}
{{- end }}

{{/* Secrets. Every helper below is called with (dict "root" $ "component" "api"). */}}
{{- define "erclair.secretName" -}}
{{- (index .root.Values .component).secret.existingSecret | default (printf "%s-%s" (include "erclair.fullname" .root) .component) -}}
{{- end }}

{{- define "erclair.optionalSecrets" -}}
API_SMTP_PASSWORD,API_MAIL_API_KEY
{{- end }}

{{/* Keys of a service that belong to the PostgreSQL and the SeaweedFS of this chart, as {key: {name, key}}. Read from the
     very Secret those pods read, so that both sides always agree. */}}
{{- define "erclair.bundledRefs" -}}
{{- $values := .root.Values -}}
{{- $refs := dict -}}
{{- if $values.postgres.enabled -}}
{{- $keys := dict "api" (dict "DB_PASSWORD" "DB_PASSWORD") "worker" (dict "DB_PASSWORD" "DB_PASSWORD") "sftpgo" (dict "SFTPGO_DB_PASSWORD" "SFTPGO_DATA_PROVIDER__PASSWORD") -}}
{{- $keys = get $keys .component | default dict -}}
{{- range $variable := $values.postgres.env -}}
{{- with get $keys $variable.name -}}
{{- $_ := set $refs . $variable.valueFrom.secretKeyRef -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- if and $values.seaweedfs.enabled (has .component (list "api" "worker")) -}}
{{- $prefix := upper .component -}}
{{- $sources := $values.seaweedfs.allInOne.secretExtraEnvironmentVars -}}
{{- $_ := set $refs (printf "%s_S3_ACCESS_KEY_ID" $prefix) (get $sources (printf "S3_%s_ACCESS_KEY" $prefix)).secretKeyRef -}}
{{- $_ := set $refs (printf "%s_S3_SECRET_ACCESS_KEY" $prefix) (get $sources (printf "S3_%s_SECRET_KEY" $prefix)).secretKeyRef -}}
{{- end -}}
{{- toYaml $refs -}}
{{- end }}

{{/* Data of the Secret the chart creates: every key that is not read elsewhere. Empty when there is none. */}}
{{- define "erclair.secretData" -}}
{{- $component := .component -}}
{{- $secret := (index .root.Values .component).secret -}}
{{- $refs := merge (include "erclair.bundledRefs" . | fromYaml) $secret.refs -}}
{{- if not $secret.existingSecret -}}
{{- range $key, $value := $secret.values -}}
{{- if not (hasKey $refs $key) -}}
{{- if $value }}
{{ $key }}: {{ $value | toString | b64enc | quote }}
{{- else if not (has $key (splitList "," (include "erclair.optionalSecrets" $))) -}}
{{- fail (printf "%s.secret.values.%s is required, unless %s.secret.existingSecret or %s.secret.refs provides it" $component $key $component $component) -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end -}}
{{- end }}

{{/* Only the variables of this service, one by one: other keys of its Secret never reach the pod. */}}
{{- define "erclair.secretEnv" -}}
{{- $refs := merge (include "erclair.bundledRefs" . | fromYaml) (index .root.Values .component).secret.refs -}}
{{- $name := include "erclair.secretName" . -}}
{{- range $key := keys (index .root.Values .component).secret.values | sortAlpha }}
{{- $ref := get $refs $key | default dict }}
- name: {{ $key }}
  valueFrom:
    secretKeyRef:
      name: {{ $ref.name | default $name | quote }}
      key: {{ $ref.key | default $key | quote }}
      {{- if has $key (splitList "," (include "erclair.optionalSecrets" $)) }}
      optional: true
      {{- end }}
{{- end }}
{{- end }}
