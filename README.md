# writing-sargable-sql

[![YouTube](https://img.shields.io/badge/YouTube-Devhops-FF0000?logo=youtube&logoColor=white)](https://www.youtube.com/@devhops)
[![Facebook](https://img.shields.io/badge/Facebook-Devhops-1877F2?logo=facebook&logoColor=white)](https://www.facebook.com/share/19ruKTdPCk/)
[![TikTok](https://img.shields.io/badge/TikTok-Devhops-000000?logo=tiktok&logoColor=white)](https://www.tiktok.com/@devhopsss)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

Agent Skill สำหรับ Claude ที่ช่วยเขียนและรีวิว raw SQL ให้ทุก predicate เป็น **sargable** — ใช้ index seek ได้ ไม่ตกไป scan

> **English:** An Agent Skill that teaches Claude to write and review raw SQL so every predicate in `WHERE`, `JOIN ON` and `HAVING` is sargable. Includes a rewrite guide for six common non-sargable patterns, implicit-conversion guidance, notes for PostgreSQL/MySQL, and a stdlib-only Python validator.

## Sargable คืออะไร

SARGable = **S**earch **ARG**ument **able** คือเงื่อนไขที่ optimizer นำไป seek บน index ได้
หลักเดียวที่ต้องจำ: **ปล่อยคอลัมน์ให้เปลือยไว้ข้างหนึ่งของตัวเปรียบเทียบ แล้วย้ายการคำนวณไปฝั่งค่า**

```sql
-- ❌ non-sargable                     -- ✅ sargable
WHERE YEAR(OrderDate) = 2026           WHERE OrderDate >= '20260101' AND OrderDate < '20270101'
WHERE Amount + 100 > 500               WHERE Amount > 400
WHERE Name LIKE '%son'                 WHERE Name LIKE 'son%'
```

## สิ่งที่ skill นี้ครอบคลุม

| # | รูปแบบ non-sargable | ตัวอย่าง |
|---|---|---|
| 1 | ฟังก์ชันครอบคอลัมน์ | `YEAR(col) = 2026`, `ISNULL(col,'N') = 'N'` |
| 2 | คอลัมน์คำนวณกับคอลัมน์ | `Price * Qty > 1000` |
| 3 | คอลัมน์คำนวณกับค่า | `DATEADD(day, 30, col) < GETDATE()` |
| 4 | Optional parameter | `col = @p OR @p IS NULL` |
| 5 | Leading wildcard | `col LIKE '%x%'` |
| 6 | CASE ครอบคอลัมน์ | `CASE WHEN ... END > 100` |

นอกจากนี้ยังมี implicit conversion (`varchar` vs `nvarchar`), การตั้งค่า parameter ใน ADO.NET / Dapper / EF Core / JDBC และหมายเหตุสำหรับ PostgreSQL และ MySQL

ตัวอย่างหลักเป็น SQL Server (T-SQL)

## โครงสร้างไฟล์

```
writing-sargable-sql/
├── SKILL.md                         # ไฟล์หลัก: workflow, กฎ, template คำตอบ
├── reference/
│   ├── patterns.md                  # วิธีแก้ 6 รูปแบบ พร้อมตัวอย่าง ❌/✅
│   ├── implicit-conversion.md       # type ไม่ตรง และการตั้งค่า ORM/driver
│   └── other-databases.md           # PostgreSQL และ MySQL
├── scripts/
│   └── check_sargable.py            # validator ตรวจ query อัตโนมัติ
└── evals/
    └── evals.json                   # สถานการณ์ทดสอบ skill
```

Claude โหลดไฟล์แบบ progressive disclosure: อ่าน `SKILL.md` เมื่อ skill ถูกเรียก และเปิดไฟล์ใน `reference/` เฉพาะเมื่อต้องใช้

## การติดตั้ง

### Claude Code

```bash
git clone https://github.com/phum-rachanon/writing-sargable-sql.git

# ใช้กับทุกโปรเจกต์
mkdir -p ~/.claude/skills
cp -r writing-sargable-sql/writing-sargable-sql ~/.claude/skills/

# หรือใช้เฉพาะโปรเจกต์เดียว (รันที่ root ของโปรเจกต์ แล้ว commit เข้า repo เพื่อแชร์ให้ทีม)
mkdir -p .claude/skills
cp -r writing-sargable-sql/writing-sargable-sql .claude/skills/
```

ต้องได้โครงสร้างแบบนี้ (`SKILL.md` อยู่ในโฟลเดอร์ชื่อ skill หนึ่งชั้น):

```
.claude/skills/
└── writing-sargable-sql/
    └── SKILL.md
```

ติดตั้งแล้วให้เปิด Claude Code ใหม่ (skill ระดับโปรเจกต์ต้องเปิดจาก root ของโปรเจกต์)

### Claude app (claude.ai / desktop)

1. zip โฟลเดอร์ `writing-sargable-sql` (หรือดาวน์โหลดจากหน้า Releases)
2. อัปโหลดในหน้าตั้งค่า Skills ของ Claude

> Skill ที่ติดตั้งในแต่ละที่ (Claude Code, Claude app, API) ไม่ sync กัน ต้องติดตั้งแยก

## การใช้งาน

skill จะถูกเรียกอัตโนมัติเมื่อคุณขอให้ Claude เขียน รีวิว หรือ optimize SQL เช่น:

- "ช่วย optimize query นี้หน่อย ช้ามาก"
- "เขียน stored procedure ค้นหาลูกค้าแบบ optional parameter"
- "รีวิว WHERE clause นี้ว่ามีอะไรทำให้ index scan ไหม"

ใน Claude Code เรียกตรง ๆ ได้ด้วย `/writing-sargable-sql`

### ใช้ validator เอง

ต้องมี Python 3.8+ (ใช้แค่ standard library ไม่ต้องติดตั้งอะไรเพิ่ม)

```bash
python writing-sargable-sql/scripts/check_sargable.py query.sql
cat query.sql | python writing-sargable-sql/scripts/check_sargable.py -
```

ตัวอย่างผลลัพธ์:

```
query.sql:2: [function-on-column] YEAR(...) wraps a column before a comparison; ...
query.sql:7: [leading-wildcard] LIKE pattern starts with '%'; ...

2 finding(s). Fix them and run again.
```

| Exit code | ความหมาย |
|---|---|
| `0` | ไม่พบปัญหา |
| `1` | พบปัญหา |
| `2` | ใช้งานผิดหรืออ่านไฟล์ไม่ได้ |

ถ้าตั้งใจเขียนแบบนั้นจริง ใส่ `-- sargable-ignore` ท้ายบรรทัดเพื่อข้าม:

```sql
AND Note LIKE '%x%' -- sargable-ignore: lookup table มีไม่กี่ร้อยแถว
```

เพราะ exit code เป็นมาตรฐาน จึงใส่ใน pre-commit hook หรือ CI ได้

**ข้อจำกัด:** validator ใช้ regex จับรูปแบบที่พบบ่อย ไม่ได้ parse SQL หรืออ่าน schema จึงไม่รู้ type จริงของคอลัมน์ และใช้แทน execution plan ไม่ได้

### ความปลอดภัย

`check_sargable.py` อ่านไฟล์ที่ระบุเท่านั้น ไม่เชื่อมต่อเครือข่าย ไม่เขียนหรือแก้ไฟล์ใด ๆ และไม่ต่อฐานข้อมูล — ตรวจโค้ดได้ในไฟล์เดียว ควรติดตั้ง skill จากแหล่งที่เชื่อถือได้และอ่านก่อนใช้เสมอ

## การทดสอบ skill

`evals/evals.json` มี 3 สถานการณ์พร้อมพฤติกรรมที่คาดหวัง ใช้เทียบคำตอบของ Claude ตอนมีและไม่มี skill และเช็กว่ายังทำงานถูกหลังแก้ไข ควรทดสอบกับหลายโมเดล (Haiku, Sonnet, Opus)

## การมีส่วนร่วม

ยินดีรับ issue และ pull request โดยเฉพาะ:

- รูปแบบ non-sargable ที่ยังไม่ครอบคลุม
- false positive / false negative ของ validator (แนบ SQL ตัวอย่างมาด้วย)
- ตัวอย่างสำหรับ database อื่น

แนวทางการเขียน skill อ้างอิงจาก [Agent Skills best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) — ให้ `SKILL.md` สั้น (ต่ำกว่า 500 บรรทัด) และอ้างอิงไฟล์ย่อยลึกแค่ชั้นเดียว

## เครดิต

- แนวคิดรูปแบบ non-sargable จาก [Non-SARGable Predicates — Brent Ozar Unlimited](https://www.brentozar.com/blitzcache/non-sargable-predicates/)
- โครงสร้าง skill ตาม [Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview) และ [Claude Code skills docs](https://code.claude.com/docs/en/skills)

โปรเจกต์นี้ไม่มีความเกี่ยวข้องหรือได้รับการรับรองจาก Brent Ozar Unlimited หรือ Anthropic

## ติดตาม Devhops

skill นี้ทำโดย **Devhops** — แชร์ความรู้ Backend และ Database (SQL Server, C#, .NET, MongoDB) เป็นภาษาไทย

- ▶️ YouTube: [Devhops](https://www.youtube.com/@devhops)
- 📘 Facebook: [Devhops](https://www.facebook.com/share/19ruKTdPCk/)
- 🎵 TikTok: [Devhops](https://www.tiktok.com/@devhopsss)

ถ้า skill นี้มีประโยชน์ ฝากกด ⭐ ให้ repo และกดติดตามช่องด้วยนะครับ

## License

[MIT](LICENSE)
