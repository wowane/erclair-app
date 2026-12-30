{{- define "erclair.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/* Prefix of the object names. Short enough for the longest suffix. */}}
{{- define "erclair.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 50 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 50 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 50 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/* Labels. Call with (dict "root" $ "component" "api"); without a component for shared objects.
     `extra` adds labels. */}}
{{- define "erclair.selectorLabels" -}}
app.kubernetes.io/name: {{ include "erclair.name" .root }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
{{- with .component }}
app.kubernetes.io/component: {{ . }}
{{- end }}
{{- end }}

{{- define "erclair.labels" -}}
{{- $labels := include "erclair.selectorLabels" . | fromYaml -}}
{{- $_ := set $labels "helm.sh/chart" (printf "%s-%s" .root.Chart.Name .root.Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-") -}}
{{- $_ := set $labels "app.kubernetes.io/version" .root.Chart.AppVersion -}}
{{- $_ := set $labels "app.kubernetes.io/managed-by" .root.Release.Service -}}
{{- $_ := set $labels "app.kubernetes.io/part-of" "erclair" -}}
{{- merge $labels (.extra | default dict) .root.Values.commonLabels | toYaml -}}
{{- end }}

{{/* `app` is what deploy/monitoring/podmonitor.yaml selects. No version here: it would restart every pod on each release. */}}
{{- define "erclair.podLabels" -}}
{{- $labels := include "erclair.selectorLabels" . | fromYaml -}}
{{- $_ := set $labels "app.kubernetes.io/part-of" "erclair" -}}
{{- $_ := set $labels "app" .component -}}
{{- merge $labels (index .root.Values .component).podLabels .root.Values.commonLabels | toYaml -}}
{{- end }}

{{/* Labels and annotations of a Deployment: the service's own win over the common ones, never over the chart's. */}}
{{- define "erclair.deploymentMetadata" -}}
{{- $service := index .root.Values .component -}}
labels:
  {{- include "erclair.labels" (dict "root" .root "component" .component "extra" $service.labels) | nindent 2 }}
{{- with merge (dict) $service.annotations .root.Values.deploymentAnnotations }}
annotations:
  {{- toYaml . | nindent 2 }}
{{- end }}
{{- end }}

{{/* Image of a service: its own registry and tag, else those of `image` */}}
{{- define "erclair.image" -}}
{{- $image := (index .root.Values .component).image -}}
{{- $registry := $image.registry | default .root.Values.image.registry -}}
{{- $tag := $image.tag | default .root.Values.image.tag | default (printf "v%s" .root.Chart.AppVersion) -}}
{{- printf "%s/%s:%s" $registry $image.repository $tag -}}
{{- end }}

{{- define "erclair.publicHost" -}}
{{- (urlParse .Values.api.env.API_PUBLIC_URL).hostname | required "api.env.API_PUBLIC_URL is required, with https:// (http:// with tls.enabled=false)" -}}
{{- end }}
