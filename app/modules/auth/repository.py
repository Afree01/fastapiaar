from datetime import UTC, datetime

from sqlalchemy import delete, or_, select, update

from app.core.repository import BaseRepository

from .models import PasswordResetToken, RefreshToken


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    model = RefreshToken

    async def find_by_hash(self, token_hash: str) -> RefreshToken | None:
        return await self.db.scalar(
            select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        )

    async def revoke_all_for_user(self, user_id: int) -> None:
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )

    async def delete_all_for_user(self, user_id: int) -> None:
        """Akhiri semua sesi user tanpa memicu deteksi pencurian.

        Dipakai saat password diganti/di-reset. Token yang dihapus (bukan dicabut) dan dipakai
        lagi oleh perangkat lama hanya ditolak sebagai "tidak valid", sehingga tidak ikut
        mengeluarkan sesi baru user tersebut.
        """
        await self.db.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))

    async def delete_unusable(self) -> int:
        """Hapus token yang sudah kedaluwarsa atau dicabut. Mengembalikan jumlahnya."""
        result = await self.db.execute(
            delete(RefreshToken).where(
                or_(
                    RefreshToken.expires_at < datetime.now(UTC),
                    RefreshToken.revoked_at.is_not(None),
                )
            )
        )
        return result.rowcount


class PasswordResetTokenRepository(BaseRepository[PasswordResetToken]):
    model = PasswordResetToken

    async def find_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        return await self.db.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )

    async def latest_for_user(self, user_id: int) -> PasswordResetToken | None:
        return await self.db.scalar(
            select(PasswordResetToken)
            .where(PasswordResetToken.user_id == user_id)
            .order_by(PasswordResetToken.created_at.desc(), PasswordResetToken.id.desc())
            .limit(1)
        )

    async def delete_for_user(self, user_id: int) -> None:
        await self.db.execute(
            delete(PasswordResetToken).where(PasswordResetToken.user_id == user_id)
        )

    async def delete_expired(self) -> int:
        result = await self.db.execute(
            delete(PasswordResetToken).where(PasswordResetToken.expires_at < datetime.now(UTC))
        )
        return result.rowcount
