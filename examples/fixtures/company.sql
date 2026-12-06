CREATE TABLE departments (id INTEGER PRIMARY KEY, name TEXT, budget INTEGER);
CREATE TABLE employees (id INTEGER PRIMARY KEY, name TEXT, dept_id INTEGER, salary INTEGER, hired_year INTEGER);
INSERT INTO departments VALUES
  (1, 'Engineering', 500000), (2, 'Sales', 200000), (3, 'Support', 120000), (4, 'Research', 300000);
INSERT INTO employees VALUES
  (1, 'Asha', 1, 120000, 2021), (2, 'Ben', 1, 95000, 2023), (3, 'Chitra', 2, 70000, 2022),
  (4, 'Dev', 2, 82000, 2020), (5, 'Esha', 3, 50000, 2024), (6, 'Farid', 1, 150000, 2019),
  (7, 'Gita', 4, 110000, 2022), (8, 'Hari', 3, 55000, 2023), (9, 'Ira', 4, 98000, 2024),
  (10, 'Jay', 2, 64000, 2021);
