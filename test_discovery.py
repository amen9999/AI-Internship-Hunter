from src.discovery.discovery_manager import discover_internships

internships = discover_internships()

print(f"{len(internships)} internships found")