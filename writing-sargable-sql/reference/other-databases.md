# PostgreSQL and MySQL

หลักเดียวกันใช้ได้ทุก database: ถ้าไม่มี index ที่ตรงกับ expression เป๊ะ ให้ปล่อยคอลัมน์เปลือยไว้
ข้อต่างคือ PostgreSQL และ MySQL 8+ สร้าง index บน expression ได้โดยตรง

## PostgreSQL

| ปัญหา | วิธีแก้ |
|---|---|
| `lower(email) = $1` | `CREATE INDEX ix_users_email_lower ON users (lower(email));` — predicate ต้องเขียน `lower(email)` ตรงกับ index |
| `col LIKE '%x%'` | `CREATE EXTENSION pg_trgm;` แล้ว `CREATE INDEX ... USING gin (col gin_trgm_ops);` |
| `col LIKE 'x%'` กับ collation ที่ไม่ใช่ C | `CREATE INDEX ... (col text_pattern_ops);` |
| `date_trunc('day', ts) = $1` | ใช้ช่วง `ts >= $1 AND ts < $1 + interval '1 day'` |
| Optional parameter | สร้าง WHERE แบบ dynamic ฝั่ง application; prepared statement แบบ generic plan มีปัญหาเดียวกับ SQL Server |
| Type mismatch | `int_col = '123'::text` ทำให้ scan — cast ฝั่งค่า ไม่ใช่ฝั่งคอลัมน์ |

## MySQL 8+

| ปัญหา | วิธีแก้ |
|---|---|
| `YEAR(d) = 2026` | ใช้ช่วงวันที่ หรือ functional index `CREATE INDEX ix ON t ((YEAR(d)));` |
| Expression ที่ใช้บ่อย | generated column `ALTER TABLE t ADD c INT AS (a * b) STORED, ADD INDEX (c);` |
| `col LIKE '%x%'` | `FULLTEXT` index + `MATCH ... AGAINST` |
| String vs number | `varchar_col = 123` แปลงทุกแถวเป็นตัวเลข → ส่งเป็น string `'123'` |
| Collation ไม่ตรงใน JOIN | ทำให้ทั้งสองคอลัมน์ใช้ charset/collation เดียวกัน |
