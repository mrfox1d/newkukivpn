import aiosqlite
import os
import uuid
import random
import string
from datetime import datetime

class Database:
    def __init__(self):
        self.path = os.getenv("DB_PATH")

    async def init_db(self):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("PRAGMA foreign_keys = ON")
            await db.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY,
                    balance REAL,
                    ref_code TEXT UNIQUE,
                    referrer_id INTEGER,
                    FOREIGN KEY (referrer_id) REFERENCES users(id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    uuid TEXT UNIQUE,
                    owner_id INTEGER,
                    name TEXT DEFAULT "Новое устройство",
                    vless_link TEXT,
                    created_at TEXT,
                    last_link_regen_time TEXT,
                    FOREIGN KEY (owner_id) REFERENCES users(id)
                )
            """)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS referrals (
                    code TEXT PRIMARY_KEY,
                    owner_id INTEGER,
                    referral_id INTEGER,
                    FOREIGN KEY (owner_id) REFERENCES users(id),
                    FOREIGN KEY (referral_id) REFERENCES users(id)
                )
            """)

    async def add_user(self, user_id: int | str, referrer_id: int | str = None):
        async with aiosqlite.connect(self.path) as db:
            ref_code = ''.join(random.choices(string.ascii_letters + string.digits, k=6))
            if referrer_id:
                await db.execute("INSERT INTO users (id, balance, ref_code, referrer_id) VALUES (?, ?, ?, ?)",
                                 (user_id, 0.0, ref_code, referrer_id))
            else:
                await db.execute("INSERT INTO users (id, balance, ref_code) VALUES (?, ?, ?)",
                                 (user_id, 0.0, ref_code))
                
    async def get_user(self, user_id: int | str):
        async with aiosqlite.connect(self.path) as db:
            row = await db.execute_fetchall("SELECT * FROM users WHERE id = ?", (user_id,))
            return row[0] if row else None
        
    async def new_device(self, uuid: str, owner_id: int | str, vless_link: str, name: str = None):
        async with aiosqlite.connect(self.path) as db:
            # Исправлено: используем datetime.now() из-за твоего импорта
            created_at = last_link_regen_time = datetime.now().isoformat()
            await db.execute("""
                INSERT INTO devices (uuid, owner_id, name, vless_link, created_at, last_link_regen_time) 
                VALUES (?, ?, ?, ?, ?, ?)
            """, (uuid, owner_id, name or "Новое устройство", vless_link, created_at, last_link_regen_time))
            await db.commit()

    # Метод для реализации удаления (когда юзер удаляет ключ)
    async def remove_device(self, device_id: int | str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("DELETE FROM devices WHERE id = ?", (device_id,))
            await db.commit()

    # Поиск пригласившего по реф-коду (нужен для /start)
    async def get_user_by_ref_code(self, ref_code: str):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute("SELECT id FROM users WHERE ref_code = ?", (ref_code,)) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None

    # Статистика рефералов для профиля
    async def get_referral_count(self, user_id: int | str):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute("SELECT COUNT(*) FROM users WHERE referrer_id = ?", (user_id,)) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else 0

    # Полная реализация обновления конфига (регенерация UUID/ссылки)
    async def update_vless_conf(self, device_id: int | str, new_uuid: str, new_link: str):
        async with aiosqlite.connect(self.path) as db:
            now = datetime.now().isoformat()
            await db.execute("""
                UPDATE devices 
                SET uuid = ?, vless_link = ?, last_link_regen_time = ? 
                WHERE id = ?
            """, (new_uuid, new_link, now, device_id))
            await db.commit()

    # Получение всех активных UUID для включения (когда баланс пополнен)
    async def get_user_uuids(self, user_id: int | str):
        async with aiosqlite.connect(self.path) as db:
            async with db.execute("SELECT uuid FROM devices WHERE owner_id = ?", (user_id,)) as cursor:
                rows = await cursor.fetchall()
                return [row[0] for row in rows]

    async def get_devices(self, owner_id: int | str):
        async with aiosqlite.connect(self.path) as db:
            rows = await db.execute_fetchall("SELECT * FROM devices WHERE owner_id = ?", (owner_id, ))
            return [dict(zip([key[0] for key in rows[0].description], row)) for row in rows] if rows else []

    async def get_device(self, id: str):
        async with aiosqlite.connect(self.path) as db:
            row = await db.execute_fetchall("SELECT * FROM devices WHERE id = ?", (id,))
            return dict(zip([key[0] for key in row[0].description], row[0])) if row else None

    async def update_balance(self, user_id: int | str, amount: float):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE users SET balance = balance + ? WHERE id = ?", (amount, user_id))
            await db.commit()

    async def parse_empty_balances(self):
        async with aiosqlite.connect(self.path) as db:
            sql = """
                SELECT d.uuid, d.owner_id 
                FROM devices d
                JOIN users u ON d.owner_id = u.id
                WHERE u.balance <= 0
            """
            async with db.execute(sql) as cursor:
                devices = await cursor.fetchall()
                return devices
        
    async def perform_daily_billing(self, cost_per_day: float = 2.3):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("""
                UPDATE users 
                SET balance = ROUND(balance - ?, 2)
                WHERE id IN (SELECT DISTINCT owner_id FROM devices)
            """, (cost_per_day,))
            
            sql_get_expired = """
                SELECT d.uuid, d.owner_id 
                FROM devices d
                JOIN users u ON d.owner_id = u.id
                WHERE u.balance <= 0
            """
            async with db.execute(sql_get_expired) as cursor:
                expired_devices = await cursor.fetchall()
                
            await db.commit()
            return expired_devices
        
    async def get_users_for_low_balance_notif(self, daily_cost: float = 2.3):
        async with aiosqlite.connect(self.path) as db:
            sql = "SELECT id FROM users WHERE balance > 0 AND balance < ?"
            async with db.execute(sql, (daily_cost,)) as cursor:
                rows = await cursor.fetchall()
                return [row[0] for row in rows]
            
    async def edit_device_name(self, id: int |str, name: str):
        async with aiosqlite.connect(self.path) as db:
            await db.execute("UPDATE devices SET name = ? WHERE id = ?", (name, id))
            await db.commit()

    async def get_referrals_count(self, user_id: int | str):
        async with aiosqlite.connect(self.path) as db:
            cursor = await db.execute("SELECT referral_id FROM referrals WHERE user_id = ?", (user_id,))
            await db.commit()
            return len(await cursor.fetchall())