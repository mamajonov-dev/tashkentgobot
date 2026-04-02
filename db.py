from typing import Optional
from typing import List
import asyncpg
import pytz
from data.config import  DB_HOST, DB_USER, DB_NAME, DB_PORT, DB_PASSWORD
TIMEZONE = "Asia/Tashkent"

TZ = pytz.timezone(TIMEZONE)

class Database:
    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self):
        self.pool = await asyncpg.create_pool(
            host=DB_HOST,
            port=DB_PORT,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD,
            min_size=5, max_size=20)

    async def close(self):
        if self.pool:
            await self.pool.close()

    async def init(self):
        async with self.pool.acquire() as conn:
            await conn.execute("""
            CREATE TABLE IF NOT EXISTS groups (
                id BIGSERIAL PRIMARY KEY,
                chat_id BIGINT NOT NULL UNIQUE,
                title TEXT,
                username TEXT,
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                last_error TEXT,
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP NOT NULL DEFAULT NOW()
            );

            CREATE INDEX IF NOT EXISTS idx_groups_active
            ON groups(is_active);

            CREATE TABLE IF NOT EXISTS posts (
                id BIGSERIAL PRIMARY KEY,
                content_type TEXT NOT NULL CHECK (content_type IN ('text', 'photo', 'video')),
                text_content TEXT,
                file_id TEXT,
                caption TEXT,
                send_time TIME NOT NULL,
                timezone TEXT NOT NULL DEFAULT 'Asia/Tashkent',
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                last_queued_date DATE,
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMP NOT NULL DEFAULT NOW()
            );

            CREATE INDEX IF NOT EXISTS idx_posts_active_send_time
            ON posts(is_active, send_time);

            CREATE TABLE IF NOT EXISTS deliveries (
                id BIGSERIAL PRIMARY KEY,
                post_id BIGINT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                group_id BIGINT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                scheduled_date DATE NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending', 'processing', 'sent', 'failed')),
                attempts INT NOT NULL DEFAULT 0,
                error_text TEXT,
                locked_at TIMESTAMP,
                sent_at TIMESTAMP,
                created_at TIMESTAMP NOT NULL DEFAULT NOW(),
                UNIQUE(post_id, group_id, scheduled_date)
            );

            CREATE INDEX IF NOT EXISTS idx_deliveries_status_created
            ON deliveries(status, created_at);

            CREATE INDEX IF NOT EXISTS idx_deliveries_processing_locked
            ON deliveries(status, locked_at);

            CREATE INDEX IF NOT EXISTS idx_deliveries_post_date
            ON deliveries(post_id, scheduled_date);


            CREATE TABLE IF NOT EXISTS post_logs (
                id BIGSERIAL PRIMARY KEY,
                post_id BIGINT NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
                group_id BIGINT NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                scheduled_date DATE NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('sent', 'failed')),
                error_text TEXT,
                sent_at TIMESTAMP,
                created_at TIMESTAMP NOT NULL DEFAULT NOW()
            );

            CREATE INDEX IF NOT EXISTS idx_post_logs_post_date
            ON post_logs(post_id, scheduled_date);


            DO $$
            BEGIN
                IF NOT EXISTS (
                    SELECT 1
                    FROM pg_constraint
                    WHERE conname = 'unique_post_group_date'
                ) THEN
                    ALTER TABLE post_logs
                    ADD CONSTRAINT unique_post_group_date
                    UNIQUE (post_id, group_id, scheduled_date);
                END IF;
            END$$;
            """)

    async def claim_due_posts(self, today, now_time, limit: int = 10):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("""
                    WITH picked AS (
                        SELECT id
                        FROM posts
                        WHERE is_active = TRUE
                          AND send_time <= $1
                          AND (last_queued_date IS NULL OR last_queued_date <> $2)
                        ORDER BY id
                        FOR UPDATE SKIP LOCKED
                        LIMIT $3
                    )
                    UPDATE posts p
                    SET last_queued_date = $2,
                        updated_at = NOW()
                    FROM picked
                    WHERE p.id = picked.id
                    RETURNING p.*
                """, now_time, today, limit)

                return rows

    # -------------------------
    # GROUPS
    # -------------------------
    async def upsert_group(self, chat_id: int, title: str, username: Optional[str]):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO groups (chat_id, title, username, is_active, last_error, updated_at)
                VALUES ($1, $2, $3, TRUE, NULL, NOW())
                ON CONFLICT (chat_id)
                DO UPDATE SET
                    title = EXCLUDED.title,
                    username = EXCLUDED.username,
                    is_active = TRUE,
                    last_error = NULL,
                    updated_at = NOW()
            """, chat_id, title, username)

    async def deactivate_group_by_internal_id(self, group_id: int, error_text: str):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                UPDATE groups
                SET is_active = FALSE,
                    last_error = $2,
                    updated_at = NOW()
                WHERE id = $1
            """, group_id, (error_text or "")[:1000])

    async def get_groups_count(self):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow("""
                SELECT
                    COUNT(*) AS total_count,
                    COUNT(*) FILTER (WHERE is_active = TRUE) AS active_count,
                    COUNT(*) FILTER (WHERE is_active = FALSE) AS inactive_count
                FROM groups
            """)

    async def get_recent_groups(self, limit: int = 20):
        async with self.pool.acquire() as conn:
            return await conn.fetch("""
                SELECT id, chat_id, title, username, is_active, last_error, created_at
                FROM groups
                ORDER BY id DESC
                LIMIT $1
            """, limit)

    # -------------------------
    # POSTS
    # -------------------------
    async def create_post(
            self,
            content_type: str,
            send_time,
            text_content: Optional[str] = None,
            file_id: Optional[str] = None,
            caption: Optional[str] = None,
    ) -> int:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("""
                INSERT INTO posts (content_type, text_content, file_id, caption, send_time, timezone)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING id
            """, content_type, text_content, file_id, caption, send_time, TIMEZONE)

            return row["id"]

    async def get_post_by_id(self, post_id: int):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow("""
                SELECT *
                FROM posts
                WHERE id = $1
            """, post_id)

    async def get_posts(self, limit: int = 20):
        async with self.pool.acquire() as conn:
            return await conn.fetch("""
                SELECT
                    p.*,
                    COALESCE(d.total_sent_today, 0) AS total_sent_today,
                    COALESCE(d.total_failed_today, 0) AS total_failed_today
                FROM posts p
                LEFT JOIN (
                    SELECT
                        post_id,
                        COUNT(*) FILTER (WHERE status = 'sent' AND scheduled_date = CURRENT_DATE) AS total_sent_today,
                        COUNT(*) FILTER (WHERE status = 'failed' AND scheduled_date = CURRENT_DATE) AS total_failed_today
                    FROM deliveries
                    GROUP BY post_id
                ) d ON d.post_id = p.id
                ORDER BY p.id DESC
                LIMIT $1
            """, limit)

    async def set_post_status(self, post_id: int, is_active: bool):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                UPDATE posts
                SET is_active = $2,
                    updated_at = NOW()
                WHERE id = $1
            """, post_id, is_active)

    async def delete_post(self, post_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                DELETE FROM posts
                WHERE id = $1
            """, post_id)

    async def get_post_stats(self, post_id: int):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow("""
                SELECT
                    COUNT(*) FILTER (WHERE status = 'pending' AND scheduled_date = CURRENT_DATE) AS pending_today,
                    COUNT(*) FILTER (WHERE status = 'processing' AND scheduled_date = CURRENT_DATE) AS processing_today,
                    COUNT(*) FILTER (WHERE status = 'sent' AND scheduled_date = CURRENT_DATE) AS sent_today,
                    COUNT(*) FILTER (WHERE status = 'failed' AND scheduled_date = CURRENT_DATE) AS failed_today
                FROM deliveries
                WHERE post_id = $1
            """, post_id)

    # -------------------------
    # ENQUEUE
    # -------------------------
    async def enqueue_due_posts(self, today, now_time):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                due_posts = await conn.fetch("""
                    SELECT id
                    FROM posts
                    WHERE is_active = TRUE
                      AND send_time <= $1
                      AND (last_queued_date IS NULL OR last_queued_date <> $2)
                    FOR UPDATE
                """, now_time, today)

                total_inserted = 0

                for row in due_posts:
                    post_id = row["id"]

                    result = await conn.execute("""
                        INSERT INTO deliveries (post_id, group_id, scheduled_date, status)
                        SELECT $1, g.id, $2, 'pending'
                        FROM groups g
                        WHERE g.is_active = TRUE
                        ON CONFLICT (post_id, group_id, scheduled_date) DO NOTHING
                    """, post_id, today)

                    await conn.execute("""
                        UPDATE posts
                        SET last_queued_date = $2,
                            updated_at = NOW()
                        WHERE id = $1
                    """, post_id, today)

                    try:
                        total_inserted += int(result.split()[-1])
                    except Exception:
                        pass

                return total_inserted

    # -------------------------
    # DELIVERIES
    # -------------------------
    async def claim_deliveries(self, limit: int = 100):
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                rows = await conn.fetch("""
                    WITH picked AS (
                        SELECT d.id
                        FROM deliveries d
                        WHERE d.status = 'pending'
                        ORDER BY d.id
                        FOR UPDATE SKIP LOCKED
                        LIMIT $1
                    )
                    UPDATE deliveries d
                    SET status = 'processing',
                        locked_at = NOW(),
                        attempts = attempts + 1
                    FROM picked
                    WHERE d.id = picked.id
                    RETURNING d.id, d.post_id, d.group_id
                """, limit)
                return rows

    async def get_delivery_payloads(self, delivery_ids: List[int]):
        async with self.pool.acquire() as conn:
            return await conn.fetch("""
                SELECT
                    d.id AS delivery_id,
                    d.post_id,
                    d.group_id,
                    g.chat_id,
                    p.content_type,
                    p.text_content,
                    p.file_id,
                    p.caption
                FROM deliveries d
                JOIN groups g ON g.id = d.group_id
                JOIN posts p ON p.id = d.post_id
                WHERE d.id = ANY($1::BIGINT[])
                ORDER BY d.id
            """, delivery_ids)

    async def mark_delivery_sent(self, delivery_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                UPDATE deliveries
                SET status = 'sent',
                    sent_at = NOW(),
                    error_text = NULL
                WHERE id = $1
            """, delivery_id)

    async def mark_delivery_failed(self, delivery_id: int, error_text: str):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                UPDATE deliveries
                SET status = 'failed',
                    error_text = $2
                WHERE id = $1
            """, delivery_id, (error_text or "")[:1000])

    async def reset_stuck_deliveries(self, minutes: int = 10):
        async with self.pool.acquire() as conn:
            result = await conn.execute("""
                UPDATE deliveries
                SET status = 'pending',
                    locked_at = NULL
                WHERE status = 'processing'
                  AND locked_at IS NOT NULL
                  AND locked_at < NOW() - ($1::text || ' minutes')::interval
            """, str(minutes))

            try:
                return int(result.split()[-1])
            except Exception:
                return 0

    async def cleanup_old_sent_deliveries(self, days: int = 15):
        async with self.pool.acquire() as conn:
            result = await conn.execute("""
                DELETE FROM deliveries
                WHERE status = 'sent'
                  AND sent_at IS NOT NULL
                  AND sent_at < NOW() - ($1::text || ' days')::interval
            """, str(days))

            try:
                return int(result.split()[-1])
            except Exception:
                return 0

    async def get_global_stats(self):
        async with self.pool.acquire() as conn:
            return await conn.fetchrow("""
                SELECT
                    (SELECT COUNT(*) FROM groups) AS total_groups,
                    (SELECT COUNT(*) FROM groups WHERE is_active = TRUE) AS active_groups,
                    (SELECT COUNT(*) FROM posts) AS total_posts,
                    (SELECT COUNT(*) FROM posts WHERE is_active = TRUE) AS active_posts,
                    (SELECT COUNT(*) FROM deliveries WHERE scheduled_date = CURRENT_DATE AND status = 'pending') AS pending_today,
                    (SELECT COUNT(*) FROM deliveries WHERE scheduled_date = CURRENT_DATE AND status = 'processing') AS processing_today,
                    (SELECT COUNT(*) FROM deliveries WHERE scheduled_date = CURRENT_DATE AND status = 'sent') AS sent_today,
                    (SELECT COUNT(*) FROM deliveries WHERE scheduled_date = CURRENT_DATE AND status = 'failed') AS failed_today
            """)

    async def get_inactive_groups(self, limit: int = 50):
        async with self.pool.acquire() as conn:
            return await conn.fetch("""
                SELECT id, chat_id, title, last_error, updated_at
                FROM groups
                WHERE is_active = FALSE
                ORDER BY updated_at DESC
                LIMIT $1
            """, limit)

    async def get_due_posts(self, today, now_time):
        async with self.pool.acquire() as conn:
            return await conn.fetch("""
                SELECT *
                FROM posts
                WHERE is_active = TRUE
                  AND send_time <= $1
                  AND (last_queued_date IS NULL OR last_queued_date <> $2)
                ORDER BY id
            """, now_time, today)

    async def mark_post_queued(self, post_id: int, today):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                UPDATE posts
                SET last_queued_date = $2,
                    updated_at = NOW()
                WHERE id = $1
            """, post_id, today)

    async def get_active_groups_for_broadcast(self):
        async with self.pool.acquire() as conn:
            return await conn.fetch("""
                SELECT id, chat_id
                FROM groups
                WHERE is_active = TRUE
                ORDER BY id
            """)

    async def get_active_groups_batch(self, last_id: int = 0, limit: int = 5000):
        async with self.pool.acquire() as conn:
            return await conn.fetch("""
                SELECT id, chat_id
                FROM groups
                WHERE is_active = TRUE
                  AND id > $1
                ORDER BY id
                LIMIT $2
            """, last_id, limit)

    async def log_sent(self, post_id: int, group_id: int, scheduled_date):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO post_logs (post_id, group_id, scheduled_date, status, sent_at)
                VALUES ($1, $2, $3, 'sent', NOW())
            """, post_id, group_id, scheduled_date)

    async def log_failed(self, post_id: int, group_id: int, scheduled_date, error_text: str):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                INSERT INTO post_logs (post_id, group_id, scheduled_date, status, error_text)
                VALUES ($1, $2, $3, 'failed', $4)
            """, post_id, group_id, scheduled_date, error_text[:1000])

    async def deactivate_group(self, group_id: int, error_text: str):
        async with self.pool.acquire() as conn:
            await conn.execute("""
                UPDATE groups
                SET is_active = FALSE,
                    last_error = $2,
                    updated_at = NOW()
                WHERE id = $1
            """, group_id, error_text[:1000])


db = Database()
