# Week 6 Performance: indexes and EXPLAIN ANALYZE

## Test data

Development database only: 50 test customers and 200,000 tickets spread over the
last 90 days across both services, made with `generate_series` and `random()`
(about 10% waiting, 60% served, 10% skipped, 20% left), then `ANALYZE tickets;`.
The database was reset afterwards (Part 6e).

## The query we measured

The waiting line for one service, the query behind the dashboard, Call next and
position in line:

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

## Before: no index

```
                                                     QUERY PLAN
--------------------------------------------------------------------------------------------------------------------
 Sort  (cost=5579.01..5604.26 rows=10101 width=12) (actual time=34.507..35.397 rows=10141 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 701kB
   ->  Seq Scan on tickets  (cost=0.00..4907.18 rows=10101 width=12) (actual time=0.053..22.252 rows=10141 loops=1)
         Filter: ((service_id = 2) AND ((status)::text = 'waiting'::text))
         Rows Removed by Filter: 189871
 Planning Time: 3.259 ms
 Execution Time: 36.281 ms
(8 rows)
```

PostgreSQL used a **Seq Scan**: it read all 200,000+ tickets and threw away 189,871
of them to keep the 10,141 waiting tickets for service 2, then sorted those in
memory. Execution time: **36.3 ms**.

## After: with ix_tickets_waiting

```
                                                                QUERY PLAN
-------------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=2968.91..2994.17 rows=10101 width=12) (actual time=15.491..16.705 rows=10140 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 701kB
   ->  Bitmap Heap Scan on tickets  (cost=238.57..2297.09 rows=10101 width=12) (actual time=2.048..6.656 rows=10140 loops=1)
         Recheck Cond: ((service_id = 2) AND ((status)::text = 'waiting'::text))
         Heap Blocks: exact=1898
         ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..236.04 rows=10101 width=0) (actual time=1.596..1.597 rows=10140 loops=1)
               Index Cond: (service_id = 2)
 Planning Time: 1.995 ms
 Execution Time: 17.634 ms
(10 rows)
```

## Comparison

| | Before | After |
| --- | --- | --- |
| How rows were found | Seq Scan on tickets | Bitmap Index Scan on `ix_tickets_waiting` |
| Rows read and thrown away | 189,871 | 0 |
| Time to find the rows | 22.3 ms | 6.7 ms |
| Execution Time | 36.3 ms | 17.6 ms (about 2x faster) |

Before the index, PostgreSQL read every one of the ~200,000 tickets and threw away
189,871 of them to find the 10,141 waiting tickets for service 2. With the partial
index `ix_tickets_waiting`, which only holds waiting tickets, it went straight to
those rows (Bitmap Index Scan, no rows removed by a filter), so finding them dropped
from 22 ms to under 7 ms and the whole query from 36 ms to 18 ms. The Sort step is
still there because about 10,000 rows match: PostgreSQL chose to read them in
table order and sort them in memory, which it judged cheaper than walking the index
in `created_at` order.
