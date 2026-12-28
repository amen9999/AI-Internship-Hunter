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
        ("Suivi en temps réel des erreurs", "Monitored the errors", "It lost real time"),
        (
            "Cycle ingénieur informatique, Cloud",
            "Engineering degree program, Cloud",
            "It lost comp",
        ),
        ("Gestion de plusieurs services Docker", "Managed Docker services", "It lost several"),
        (
            "Ajout du build, des tests et des contrôles",
            "Added the build and the tests",
            "It lost a part of a list",
        ),
        ("Mise en conformité RGPD des données", "Made the data comply with GDPR", ""),
        ("Budget de 1,5 M€ au 2e trimestre", "Budget of €1.5M in Q2", ""),
        ("Encadrement d'une équipe de quatre personnes", "Led a team of 4", ""),
        ("Mise à jour du site web de l'entreprise", "Updated the company website", ""),
    ],
)
def test_finds_what_a_line_lost(old, new, reason):
    found = what_is_lost(new, old)
    assert found.startswith(reason) and bool(found) == bool(reason)
