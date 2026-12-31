{{/* Pod annotations; podAnnotations wins. A changed configuration restarts the pods, except Secrets the chart does not
     create. Call with (dict "root" $ "component" "api" "metricsPort" 9101 "secrets" true). */}}
{{- define "erclair.podAnnotations" -}}
{{- $root := .root -}}
{{- $annotations := dict "checksum/config" (include "erclair.configData" . | sha256sum) -}}
{{- if .secrets -}}
{{- $_ := set $annotations "checksum/secrets" (include "erclair.secretData" . | sha256sum) -}}
{{- end -}}
{{- with .metricsPort -}}
{{- $_ := set $annotations "prometheus.io/scrape" "true" -}}
{{- $_ := set $annotations "prometheus.io/port" (toString .) -}}
{{- $_ := set $annotations "prometheus.io/path" "/metrics" -}}
{{- end -}}
{{- range $key, $value := (index $root.Values .component).podAnnotations -}}
{{- $_ := set $annotations $key (include "erclair.string" $value) -}}
{{- end -}}
{{- toYaml $annotations -}}
{{- end }}

{{/* Pod settings the services share */}}
{{- define "erclair.podSpec" -}}
{{- $values := .root.Values -}}
{{- $service := index $values .component -}}
automountServiceAccountToken: false
enableServiceLinks: false
{{- with $values.imagePullSecrets }}
imagePullSecrets:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with $service.podSecurityContext }}
securityContext:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- $nodeSelector := merge (dict) ($service.nodeSelector | default dict) $values.nodeSelector }}
{{- with $nodeSelector }}
nodeSelector:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with $values.tolerations }}
tolerations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- with $values.affinity }}
affinity:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}
