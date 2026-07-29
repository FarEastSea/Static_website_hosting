from fastapi import APIRouter, HTTPException, status

from app.database import db_session
from app.models import is_valid_slug, public_site_payload

router = APIRouter(prefix="/api/runtime", tags=["runtime"])


@router.get("/{slug}.json")
def site_runtime_config(slug: str) -> dict:
    if not is_valid_slug(slug):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

    with db_session() as db:
        site = db.execute("SELECT * FROM sites WHERE slug = ? AND is_active = 1", (slug,)).fetchone()
        if site is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Site not found")

        active_sites = db.execute(
            """
            SELECT slug, name, description
            FROM sites
            WHERE is_active = 1
            ORDER BY name ASC
            """
        ).fetchall()
        linked_sites = db.execute(
            """
            SELECT target.slug, target.name, target.description, links.relation
            FROM site_links links
            JOIN sites target ON target.id = links.target_site_id
            WHERE links.source_site_id = ? AND target.is_active = 1
            ORDER BY target.name ASC
            """,
            (site["id"],),
        ).fetchall()

    return {
        "site": public_site_payload(site),
        "platform": {
            "api_base": "/api",
            "sites_base": "/sites",
        },
        "navigation": [public_site_payload(row) for row in active_sites],
        "links": [
            {
                "slug": row["slug"],
                "name": row["name"],
                "description": row["description"],
                "relation": row["relation"],
                "url": f"/sites/{row['slug']}/",
            }
            for row in linked_sites
        ],
        "features": {
            "shared_navigation": True,
            "site_links": True,
        },
    }
