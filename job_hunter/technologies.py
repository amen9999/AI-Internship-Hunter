"""Names of common tools and methods, by field.

They complete the skills found by Gemini, and find a technology in a letter even when it is
written without a capital. Common words such as "chef" or "slack" are left out.
"""

FIELDS = {
    "IT": """
        Kubernetes, Docker, Docker Compose, Podman, Helm, K3s, OpenShift, Rancher, ArgoCD, FluxCD,
        GitOps, AWS, Azure, GCP, OpenStack, Terraform, OpenTofu, Pulumi, CloudFormation, Ansible,
        Vagrant, Packer, CI/CD, GitHub Actions, GitLab, GitLab CI, Jenkins, CircleCI, Azure DevOps,
        SonarQube, Trivy, Nexus, Artifactory, Prometheus, Grafana, Loki, Alertmanager, ELK,
        Elasticsearch, Logstash, Kibana, Datadog, Zabbix, Nagios, Splunk, OpenTelemetry, Jaeger,
        Git, GitHub, Linux, Bash, PowerShell, Python, Java, JavaScript, TypeScript, Golang, Rust,
        PHP, Node.js, Angular, Django, Flask, FastAPI, Spring Boot, Nginx, Traefik, HAProxy, Istio,
        Cilium, Keycloak, PostgreSQL, MySQL, MariaDB, MongoDB, Redis, Cassandra, Kafka, RabbitMQ,
        Airflow, Spark, Hadoop, Snowflake, Databricks, Proxmox, VMware, React, Vue.js, Pandas,
        NumPy, TensorFlow, PyTorch, scikit-learn, CloudWatch, SQL, OWASP Dependency-Check
    """,
    "Data and office": """
        Excel, PowerPoint, Microsoft Word, Microsoft Office, Google Workspace, VBA, Power BI,
        Tableau, Looker Studio, Qlik, Alteryx, Jira, Confluence, Trello, Asana, Airtable, Zapier,
        SharePoint, Scrum, Six Sigma, MS Project, Microsoft Project
    """,
    "Sales and marketing": """
        Salesforce, HubSpot, Zoho CRM, Pipedrive, Zendesk, Freshdesk, Google Analytics, Google Ads,
        Google Tag Manager, Google Search Console, Meta Ads, Facebook Ads, LinkedIn Ads, TikTok Ads,
        SEO, Semrush, Ahrefs, Hootsuite, Mailchimp, Klaviyo, WordPress, Shopify, PrestaShop,
        Magento, WooCommerce
    """,
    "Design, photo and video": """
        Photoshop, Illustrator, InDesign, Lightroom, Premiere Pro, After Effects, Final Cut Pro,
        DaVinci Resolve, Figma, Canva, Adobe XD, Blender, Cinema 4D, 3ds Max
    """,
    "Finance, accounting and people": """
        SAP, Odoo, ERPNext, NetSuite, QuickBooks, Xero, Cegid, Sage 100, Sage X3, Sage 50, DATEV,
        Silae, ADP, SuccessFactors, BambooHR, IFRS, GAAP, Bloomberg Terminal
    """,
    "Engineering and industry": """
        AutoCAD, SolidWorks, CATIA, Revit, ArchiCAD, SketchUp, Fusion 360, Siemens NX, Civil 3D,
        Navisworks, Tekla, Primavera P6, BIM, ANSYS, Abaqus, COMSOL, MATLAB, Simulink, LabVIEW,
        SCADA, TIA Portal, EPLAN, Altium Designer, KiCad, Arduino, Raspberry Pi, STM32, VHDL,
        Verilog, ArcGIS, QGIS, ISO 9001, ISO 14001, AMDEC, FMEA
    """,
    "Science, health and food": """
        HPLC, qPCR, SPSS, Stata, NVivo, Minitab, EViews, GraphPad Prism, ImageJ, HACCP, CPR,
        BLS, ACLS
    """,
    "Travel and teaching": """
        Amadeus, Galileo GDS, Opera PMS, Moodle, Google Classroom
    """,
}
TECHNOLOGIES = [
    name.strip() for names in FIELDS.values() for name in " ".join(names.split()).split(",")
]
# A project that serves a Flask application doesn't prove that the candidate knows Flask
FRAMEWORKS = set("flask,django,fastapi,spring boot,node.js,angular,react,vue.js".split(","))
