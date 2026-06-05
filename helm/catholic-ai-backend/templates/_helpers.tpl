{{- define "catholic-ai-backend.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "catholic-ai-backend.fullname" -}}
{{- printf "%s-%s" .Release.Name (include "catholic-ai-backend.name" .) | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "catholic-ai-backend.labels" -}}
app.kubernetes.io/name: {{ include "catholic-ai-backend.name" . }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "catholic-ai-backend.selectorLabels" -}}
app.kubernetes.io/name: {{ include "catholic-ai-backend.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{- define "catholic-ai-backend.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "catholic-ai-backend.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}
