from ${core}.repository import BaseRepository

from .models import ${class_name}


class ${class_name}Repository(BaseRepository[${class_name}]):
    """Akses database ${class_name}. CRUD dasar diwarisi dari BaseRepository;
    tambahkan query khusus di sini."""

    model = ${class_name}
