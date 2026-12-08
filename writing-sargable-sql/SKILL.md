---
name: writing-sargable-sql
description: Writes and reviews raw SQL so every predicate in WHERE, JOIN ON and HAVING is sargable and can use an index seek. Use when writing, rewriting, optimizing or reviewing hand-written SQL, stored procedures or T-SQL, or when the user mentions slow queries, index scans, non-SARGable predicates or implicit conversion.
---

# Writing Sargable SQL

## หลักเดียวที่ต้องยึด

**คอลัมน์ต้องอยู่ "เปลือย" ข้างหนึ่งของตัวเปรียบเทียบ** ห้ามครอบด้วยฟังก์ชัน ห้ามคำนวณ ห้ามให้ถูกแปลง type
ย้ายการคำนวณทั้งหมดไปฝั่งค่าหรือ parameter

```sql
-- ❌ non-sargable                     -- ✅ sargable
WHERE YEAR(OrderDate) = 2026           WHERE OrderDate >= '20260101' AND OrderDate < '20270101'
WHERE Amount + 100 > 500               WHERE Amount > 400
WHERE Name LIKE '%son'                 WHERE Name LIKE 'son%'
```

## Workflow

คัดลอก checklist นี้แล้วติ๊กไปทีละข้อ:

```
Sargable SQL Progress:
- [ ] Step 1: ระบุทุก predicate ใน WHERE, JOIN ON, HAVING และ subquery
- [ ] Step 2: เทียบแต่ละ predicate กับ 6 รูปแบบด้านล่าง
- [ ] Step 3: เขียนใหม่ตาม reference/patterns.md
- [ ] Step 4: ตรวจ data type ของ parameter/literal ให้ตรงกับคอลัมน์
- [ ] Step 5: รัน validator แล้วแก้จนผ่าน
- [ ] Step 6: สรุปว่าแก้ predicate ไหน และควรมี index อะไรรองรับ
```

**Step 5 — Validator (feedback loop):**

```bash
python scripts/check_sargable.py path/to/query.sql
```

- ถ้ามี finding ให้กลับไป Step 3 แล้วรันซ้ำ ทำต่อเมื่อไม่มี finding เหลือ
- ถ้า finding นั้นตั้งใจไว้ (เช่น `%x%` บนตาราง lookup เล็ก) ให้ใส่ comment `-- sargable-ignore` บนบรรทัดนั้นและบอกเหตุผลผู้ใช้
- validator ใช้ regex จับรูปแบบที่พบบ่อย ไม่ได้แทน execution plan จริง

## 6 รูปแบบ non-sargable

| # | รูปแบบ | ตัวอย่าง |
|---|---|---|
| 1 | ฟังก์ชันครอบคอลัมน์ | `YEAR(col) = 2026`, `ISNULL(col,'N') = 'N'` |
| 2 | คอลัมน์คำนวณกับคอลัมน์ | `Price * Qty > 1000` |
| 3 | คอลัมน์คำนวณกับค่า | `DATEADD(day, 30, col) < GETDATE()` |
| 4 | Optional parameter | `col = @p OR @p IS NULL` |
| 5 | Leading wildcard | `col LIKE '%x'`, `col LIKE '%x%'` |
| 6 | CASE ครอบคอลัมน์ | `CASE WHEN Type = 1 THEN Price ELSE Cost END > 100` |

**วิธีแก้แต่ละรูปแบบพร้อมตัวอย่าง**: ดู [reference/patterns.md](reference/patterns.md)

## กฎที่ต้องทำตาม (MUST)

- MUST ใช้ช่วงแบบ half-open `>= start AND < next_start` สำหรับวันที่ ห้ามใช้ `BETWEEN` กับ datetime
- MUST ประกาศ parameter ให้ type และ length ตรงกับคอลัมน์ (`varchar` vs `nvarchar`, `int` vs `varchar`)
- MUST ใช้ parameter เสมอ ห้ามต่อ string จากค่าที่ผู้ใช้ส่งมา รวมถึงใน dynamic SQL
- MUST ห้ามใช้ scalar UDF ใน WHERE หรือ JOIN ON

**Implicit conversion และการตั้งค่า parameter ใน ORM/driver**: ดู [reference/implicit-conversion.md](reference/implicit-conversion.md)

## ถ้าเขียนใหม่ให้ sargable ไม่ได้

ใช้ตามลำดับนี้:

1. **Computed column (`PERSISTED`) + index** สำหรับค่าที่ derive จากคอลัมน์
2. **#temp table** สำหรับเก็บค่าที่คำนวณไว้ก่อน แล้วค่อย join
3. **แก้ข้อมูลต้นทาง** เช่น trim, normalize ตัวพิมพ์ หรือใช้ type ที่ถูกต้องตั้งแต่ตอนเขียนข้อมูลลง

## Database อื่น

ตัวอย่างหลักเป็น SQL Server (T-SQL) สำหรับ PostgreSQL และ MySQL: ดู [reference/other-databases.md](reference/other-databases.md)

## รูปแบบคำตอบ

เมื่อรีวิวหรือเขียน query ให้ตอบตาม template นี้:

```
**Query ที่แก้แล้ว**
<sql>

**สิ่งที่เปลี่ยน**
- <predicate เดิม> → <predicate ใหม่>: <เหตุผลสั้น ๆ>

**Index ที่แนะนำ**
- <CREATE INDEX ...> หรือ "ใช้ index เดิมได้"
```
