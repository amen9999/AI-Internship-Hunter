import pytest

from job_hunter.details import what_is_lost

FRENCH = "Automatisation du provisionnement des ressources EC2, S3 et RDS"


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        (FRENCH, "Automated provisioning", "It lost EC2, S3, RDS"),
        (FRENCH, "Automated the provisioning of EC2, S3 and RDS resources", ""),
        ("Mise en place de 3 alarmes CloudWatch", "Set up three CloudWatch alarms", ""),
        ("Mise en place de 3 alarmes CloudWatch", "Set up CloudWatch alarms", "It lost 3"),
        ("Création d'une BDD pour les tests", "Created a database for tests", ""),
        (
            "Configuration de Prometheus pour la collecte de métriques applicatives",
            "Configured Prometheus",
            "It is much shorter",
        ),
        ("Mise en œuvre d'une plateforme GitOps", "Implemented a GitOps platform", ""),
    ],
)
def test_finds_what_a_line_lost(old, new, reason):
    found = what_is_lost(new, old)
    assert found.startswith(reason) and bool(found) == bool(reason)
