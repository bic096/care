import json
from pathlib import Path
from django.core.management.base import BaseCommand
from django.db import transaction
from care.emr.models.organization import Organization


class Command(BaseCommand):
    help = "Seed Sudan states and districts as govt Organizations"

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default="sudan_states_districts.json",
            help="Path to the Sudan states and districts JSON file",
        )
        parser.add_argument(
            "--deactivate-existing-govt",
            action="store_true",
            help="Set active=False on existing govt organizations not in Sudan",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        data_path = Path(options["file"])
        items = json.loads(data_path.read_text(encoding="utf-8"))

        created_ids = set()

        for entry in items:
            state_name = entry["state"].strip()
            state_slug = entry["slug"].strip()
            districts = [
                d.strip() for d in entry["districts"].split(",") if d.strip()
            ]

            state_org, _ = Organization.objects.get_or_create(
                name=state_name,
                org_type="govt",
                parent=None,
                defaults={
                    "description": f"{state_name} state, Sudan",
                    "metadata": {"slug": state_slug, "country": "SD"},
                    "active": True,
                },
            )
            if not state_org.active:
                state_org.active = True
                state_org.save(update_fields=["active"])
            created_ids.add(state_org.id)

            for district_name in districts:
                district_org, _ = Organization.objects.get_or_create(
                    name=district_name,
                    org_type="govt",
                    parent=state_org,
                    defaults={
                        "description": f"{district_name} district, {state_name}",
                        "metadata": {
                            "state_slug": state_slug,
                            "country": "SD",
                        },
                        "active": True,
                    },
                )
                if not district_org.active:
                    district_org.active = True
                    district_org.save(update_fields=["active"])
                created_ids.add(district_org.id)

        if options["deactivate_existing_govt"]:
            deactivated = (
                Organization.objects.filter(org_type="govt")
                .exclude(id__in=created_ids)
                .update(active=False)
            )
            self.stdout.write(f"Deactivated {deactivated} non-Sudan govt orgs.")

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(items)} Sudan states and child districts."
            )
        )