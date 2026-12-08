# Implicit Conversion

เมื่อ type สองฝั่งไม่ตรงกัน SQL Server จะใส่ `CONVERT_IMPLICIT` ให้ฝั่งที่มี data type precedence ต่ำกว่า
ถ้าฝั่งนั้นเป็นคอลัมน์ predicate จะกลายเป็น non-sargable (เหมือนครอบคอลัมน์ด้วยฟังก์ชัน)

## ตัวอย่าง

```sql
-- AccountNo เป็น varchar(20)

-- ❌ N'...' เป็น nvarchar (precedence สูงกว่า) → แปลงทั้งคอลัมน์
WHERE AccountNo = N'A001'

-- ❌ int มี precedence สูงกว่า varchar → แปลงทั้งคอลัมน์ และ error ได้ถ้ามีค่าที่ไม่ใช่ตัวเลข
WHERE AccountNo = 1001

-- ✅
WHERE AccountNo = 'A001'
WHERE AccountNo = '1001'
```

## Parameter

```sql
-- ❌
DECLARE @AccountNo nvarchar(50) = N'A001';
-- ✅
DECLARE @AccountNo varchar(20) = 'A001';
```

## JOIN

ทั้งสองฝั่งของ `JOIN ON` ต้องเป็น type และ collation เดียวกัน ถ้าไม่ตรง ให้แก้ schema ไม่ใช่ใส่ `CAST` ใน ON

## ORM / Driver

driver หลายตัวส่ง string เป็น nvarchar โดยค่าเริ่มต้น ต้องระบุ type เอง:

| Stack | ปัญหา | วิธีแก้ |
|---|---|---|
| ADO.NET | `AddWithValue("@p", "A001")` ส่ง nvarchar | `Add("@p", SqlDbType.VarChar, 20).Value = "A001"` |
| Dapper | string ส่งเป็น nvarchar(4000) | `new DbString { Value = "A001", IsAnsi = true, Length = 20 }` |
| EF Core | ไม่ได้ map type ของคอลัมน์ | `.HasColumnType("varchar(20)")` หรือ `.IsUnicode(false)` |
| JDBC (mssql) | `sendStringParametersAsUnicode=true` | ตั้งเป็น `false` ใน connection string ถ้าคอลัมน์ส่วนใหญ่เป็น varchar |

## วิธีตรวจ

ดู execution plan หา warning `CONVERT_IMPLICIT` หรือ "Type conversion in expression ... may affect CardinalityEstimate / SeekPlan"
