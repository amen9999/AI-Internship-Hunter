"""Names of common Cloud and DevOps technologies.

They complete the skills found by Gemini, and find a technology in a letter even when it is
written without a capital. Names that are also common words, such as "chef", are left out.
"""

TECHNOLOGIES = """
Kubernetes, Docker, Docker Compose, Podman, Helm, K3s, OpenShift, Rancher, ArgoCD, FluxCD, GitOps,
AWS, Azure, GCP, OpenStack, Terraform, OpenTofu, Pulumi, CloudFormation, Ansible, Vagrant, Packer,
CI/CD, GitHub Actions, GitLab, GitLab CI, Jenkins, CircleCI, Azure DevOps, SonarQube, Trivy, Nexus,
Artifactory, Prometheus, Grafana, Loki, Alertmanager, ELK, Elasticsearch, Logstash, Kibana, Datadog,
Zabbix, Nagios, Splunk, OpenTelemetry, Jaeger, Git, GitHub, Linux, Bash, PowerShell, Python, Java,
JavaScript, TypeScript, Golang, Rust, PHP, Node.js, Angular, Django, Flask, FastAPI, Spring Boot,
Nginx, Traefik, HAProxy, Istio, Cilium, Keycloak, PostgreSQL, MySQL, MariaDB, MongoDB, Redis,
Cassandra, Kafka, RabbitMQ, Airflow, Spark, Hadoop, Snowflake, Databricks, Proxmox, VMware
"""
TECHNOLOGIES = [name.strip() for name in TECHNOLOGIES.replace("\n", " ").split(",")]
