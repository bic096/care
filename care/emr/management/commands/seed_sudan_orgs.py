import json
from pathlib import Path
from django.core.management.base import BaseCommand
from django.db import transaction
from django.db.models.deletion import ProtectedError
from care.emr.models.organization import Organization


class Command(BaseCommand):
    help = "Seed Sudan states and districts, soft-delete old govt orgs, and rebuild tree caches"

    def add_arguments(self, parser):
        parser.add_argument(
            "--file",
            default="/tmp/sudan_states_districts.json",
            help="Path to the Sudan states and districts JSON file",
        )
        parser.add_argument(
            "--deactivate-existing-govt",
            action="store_true",
            help="Deactivate and soft-delete existing govt organizations not in Sudan",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        data_path = Path(options["file"])
        items = json.loads(data_path.read_text(encoding="utf-8"))

        sudan_ids = set()
        state_objs = []
        district_objs = []

        # 1. Seed states and districts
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
            sudan_ids.add(state_org.id)
            state_objs.append(state_org)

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
                sudan_ids.add(district_org.id)
                district_objs.append(district_org)

        # 2. Deactivate and soft-delete non-Sudan govt orgs (leaf nodes first)
        if options["deactivate_existing_govt"]:
            old_qs = (
                Organization.objects.filter(org_type="govt")
                .exclude(id__in=sudan_ids)
                .order_by("-level_cache")
            )
            old_qs.update(active=False)

            deleted_count = 0
            skipped = []

            for org in old_qs:
                try:
                    org.delete()
                    deleted_count += 1
                except ProtectedError:
                    skipped.append(f"{org.name} ({org.id})")

            self.stdout.write(f"Soft-deleted {deleted_count} non-Sudan govt orgs.")
            if skipped:
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipped {len(skipped)} referenced orgs: {', '.join(skipped)}"
                    )
                )

        # 3. Rebuild tree caches top-down (has_children, level_cache, cached_parent_json)
        for state_org in state_objs:
            state_org.save()

        for district_org in district_objs:
            district_org.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"Active Sudan hierarchy ready: {len(state_objs)} states, {len(district_objs)} districts."
            )
        )
