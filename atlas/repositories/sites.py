from sqlalchemy import select
from sqlalchemy.orm import Session

from atlas.models import Site


class SiteRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def by_slug(self, slug: str, include_deleted: bool = False) -> Site | None:
        query = select(Site).where(Site.slug == slug)
        if not include_deleted:
            query = query.where(Site.status != "deleted")
        return self.session.scalar(query)
