# Non-sargable Patterns and Fixes

## Contents
1. ฟังก์ชันครอบคอลัมน์
2. คอลัมน์คำนวณกับคอลัมน์
3. คอลัมน์คำนวณกับค่า
4. Optional parameter (catch-all)
5. Leading wildcard
6. CASE ครอบคอลัมน์
7. OR ที่ทำให้ scan

---

## 1. ฟังก์ชันครอบคอลัมน์ — `function(column) = something`

```sql
-- ❌
WHERE YEAR(OrderDate) = 2026
WHERE CONVERT(varchar(10), OrderDate, 112) = '20261208'
WHERE DATEDIFF(day, OrderDate, GETDATE()) <= 7
WHERE UPPER(Email) = 'A@B.COM'
WHERE LEFT(Code, 3) = 'ABC'
WHERE SUBSTRING(Code, 1, 3) = 'ABC'
WHERE ISNULL(Status, 'N') = 'N'
WHERE COALESCE(Status, 'N') = 'N'
WHERE LTRIM(RTRIM(Name)) = @Name

-- ✅
WHERE OrderDate >= '20260101' AND OrderDate < '20270101'
WHERE OrderDate >= '20261208' AND OrderDate < '20261209'
WHERE OrderDate >= DATEADD(day, -7, CAST(GETDATE() AS date))
WHERE Email = 'a@b.com'          -- ใช้ collation แบบ case-insensitive (_CI_)
WHERE Code LIKE 'ABC%'
WHERE Code LIKE 'ABC%'
WHERE (Status = 'N' OR Status IS NULL)
WHERE (Status = 'N' OR Status IS NULL)
WHERE Name = @Name               -- trim ตอนเขียนข้อมูลลงแทน
```

หมายเหตุ:
- `CAST(col AS date) = @d` ใน SQL Server เป็นกรณีพิเศษที่บางครั้ง seek ได้ แต่ cardinality estimate ไม่แม่น ให้ใช้ช่วงวันที่แทน
- Scalar UDF บนคอลัมน์แย่ที่สุด เพราะถูกเรียกทีละแถวและขวาง parallelism

## 2. คอลัมน์คำนวณกับคอลัมน์ — `column + column = something`

```sql
-- ❌
WHERE Price * Qty > 1000
WHERE FirstName + ' ' + LastName = @FullName

-- ✅ computed column + index
ALTER TABLE dbo.OrderLines ADD LineTotal AS (Price * Qty) PERSISTED;
CREATE INDEX IX_OrderLines_LineTotal ON dbo.OrderLines (LineTotal);
-- แล้วใช้
WHERE LineTotal > 1000

-- ✅ แยก parameter
WHERE FirstName = @FirstName AND LastName = @LastName
```

## 3. คอลัมน์คำนวณกับค่า — `column + value = something`

ย้ายตัวเลขข้ามฝั่งตามหลักพีชคณิต

```sql
-- ❌
WHERE Amount + 100 > 500
WHERE Salary * 1.1 > @Limit
WHERE DATEADD(day, 30, CreatedAt) < GETDATE()

-- ✅
WHERE Amount > 400
WHERE Salary > @Limit / 1.1
WHERE CreatedAt < DATEADD(day, -30, GETDATE())
```

## 4. Optional parameter (catch-all) — `column = @p OR @p IS NULL`

plan ถูก cache ครั้งเดียวและใช้กับทุกชุดค่า parameter จึงมักออกมาเป็น scan

**ค่าเริ่มต้น**: ใช้ `OPTION (RECOMPILE)`
**ใช้ dynamic SQL แทนเมื่อ**: query ถูกเรียกบ่อยมากจนต้นทุนการ compile มีผล

```sql
-- ✅ Default: OPTION (RECOMPILE)
SELECT OrderId, CustomerId, Status
FROM dbo.Orders
WHERE (CustomerId = @CustomerId OR @CustomerId IS NULL)
  AND (Status = @Status OR @Status IS NULL)
OPTION (RECOMPILE);

-- ✅ High-frequency: parameterized dynamic SQL
DECLARE @sql nvarchar(max) =
    N'SELECT OrderId, CustomerId, Status FROM dbo.Orders WHERE 1 = 1';
IF @CustomerId IS NOT NULL SET @sql += N' AND CustomerId = @CustomerId';
IF @Status     IS NOT NULL SET @sql += N' AND Status = @Status';

EXEC sys.sp_executesql
     @sql,
     N'@CustomerId int, @Status varchar(20)',
     @CustomerId = @CustomerId,
     @Status     = @Status;
```

ใน application code: เติม WHERE เฉพาะเงื่อนไขที่มีค่า และยังคงส่งค่าเป็น parameter

## 5. Leading wildcard — `column LIKE '%something%'`

```sql
-- ❌
WHERE Name LIKE '%son'
WHERE Name LIKE '%son%'

-- ✅ ถ้าความต้องการจริงคือค้นจากต้นคำ
WHERE Name LIKE 'son%'

-- ✅ ค้นท้ายคำ: computed column แบบกลับด้าน + index
ALTER TABLE dbo.People ADD NameReversed AS REVERSE(Name) PERSISTED;
CREATE INDEX IX_People_NameReversed ON dbo.People (NameReversed);
WHERE NameReversed LIKE REVERSE(@Suffix) + '%'

-- ✅ ค้นกลางคำ: Full-Text Search
WHERE CONTAINS(Name, '"son*"')
```

ถ้าต้องใช้ `%x%` บนตารางเล็กจริง ๆ ให้ยอมรับการ scan และใส่ `-- sargable-ignore` พร้อมเหตุผล

## 6. CASE ครอบคอลัมน์ — `CASE WHEN ... END` ในฝั่งคอลัมน์

```sql
-- ✅ ใช้ได้: CASE อยู่ฝั่งค่า ไม่ได้ครอบคอลัมน์
WHERE Status = CASE WHEN @Type = 1 THEN 'A' ELSE 'B' END

-- ❌ คอลัมน์ถูกครอบ
WHERE CASE WHEN Type = 1 THEN Price ELSE Cost END > 100

-- ✅ แตกเป็นเงื่อนไขตรง ๆ
WHERE (Type = 1  AND Price > 100)
   OR (Type <> 1 AND Cost  > 100)
```

## 7. OR ที่ทำให้ scan

ถ้า `OR` ระหว่างคนละคอลัมน์ทำให้ได้ scan ให้แยกเป็น `UNION ALL` เพื่อให้แต่ละชุด seek ได้ (กันแถวซ้ำด้วยเงื่อนไขตรงข้าม)

```sql
-- ❌
WHERE CustomerId = @Id OR SalesRepId = @Id

-- ✅
SELECT OrderId FROM dbo.Orders WHERE CustomerId = @Id
UNION ALL
SELECT OrderId FROM dbo.Orders WHERE SalesRepId = @Id
                                 AND (CustomerId <> @Id OR CustomerId IS NULL);
```
