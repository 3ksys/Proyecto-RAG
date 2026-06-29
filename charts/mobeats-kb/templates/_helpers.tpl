{{/*
_helpers.tpl — Shared label and name helpers for mobeats-kb Helm chart.
These templates enforce the naming conventions defined in docs/conventions/naming.md
and ADR-011/ADR-013. Use them in every workload template.
*/}}

{{/*
Expand the name of the chart.
*/}}
{{- define "mobeats-kb.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Create a default fully qualified app name.
Truncated at 63 chars because some Kubernetes name fields have limits.
*/}}
{{- define "mobeats-kb.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{/*
Create chart name and version as used by the chart label.
*/}}
{{- define "mobeats-kb.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{/*
Common labels — applied to ALL resources.
Follows app.kubernetes.io/* standard + mobeats.io/env custom label.
See: docs/conventions/naming.md §3 Labels Kubernetes
*/}}
{{- define "mobeats-kb.labels" -}}
helm.sh/chart: {{ include "mobeats-kb.chart" . }}
app.kubernetes.io/name: {{ include "mobeats-kb.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: mobeats-kb
mobeats.io/env: {{ .Values.global.env | default "local" | quote }}
{{- end }}

{{/*
Selector labels — used in matchLabels (subset of common labels, must be stable).
*/}}
{{- define "mobeats-kb.selectorLabels" -}}
app.kubernetes.io/name: {{ include "mobeats-kb.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}

{{/*
Component labels for a specific workload.
Usage: {{ include "mobeats-kb.componentLabels" (dict "component" "api" "root" .) }}
*/}}
{{- define "mobeats-kb.componentLabels" -}}
{{ include "mobeats-kb.labels" .root }}
app.kubernetes.io/component: {{ .component | quote }}
{{- end }}

{{/*
Component selector labels (for matchLabels in Deployments/Services).
Usage: {{ include "mobeats-kb.componentSelectorLabels" (dict "component" "api" "root" .) }}
*/}}
{{- define "mobeats-kb.componentSelectorLabels" -}}
{{ include "mobeats-kb.selectorLabels" .root }}
app.kubernetes.io/component: {{ .component | quote }}
{{- end }}

{{/*
Service name helper — enforces mobeats-kb-{role} prefix convention.
Usage: {{ include "mobeats-kb.serviceName" (dict "role" "api" "root" .) }}
*/}}
{{- define "mobeats-kb.serviceName" -}}
{{- printf "mobeats-kb-%s" .role }}
{{- end }}

{{/*
Image tag helper — returns the configured image tag.
:latest is PROHIBITED; enforced by convention, not this helper.
*/}}
{{- define "mobeats-kb.imageTag" -}}
{{- .Values.image.tag | default "0.1.0-main-0000000" }}
{{- end }}

{{/*
Backend ServiceAccount name — used by api/worker/rag (NOT the frontend).
In AWS it carries the IRSA annotation (eks.amazonaws.com/role-arn). The IRSA role trust
expects this EXACT name in the app namespace (terraform modules/iam → mobeats-kb-backend).
*/}}
{{- define "mobeats-kb.serviceAccountName" -}}
{{- (.Values.serviceAccount).name | default "mobeats-kb-backend" -}}
{{- end }}
