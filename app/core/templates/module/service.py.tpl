from typing import Annotated

from fastapi import Depends

from ${core}.database import DBSession
from ${core}.service import BaseService

from .models import ${class_name}
from .repository import ${class_name}Repository


class ${class_name}Service(BaseService[${class_name}]):
    """Logika bisnis ${class_name}. CRUD dasar diwarisi dari BaseService;
    override method-nya untuk menambah aturan bisnis."""

    repository_class = ${class_name}Repository


def get_${module}_service(db: DBSession) -> ${class_name}Service:
    return ${class_name}Service(db)


${class_name}ServiceDep = Annotated[${class_name}Service, Depends(get_${module}_service)]
