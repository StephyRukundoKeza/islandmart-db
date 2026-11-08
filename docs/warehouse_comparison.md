# Warehouse comparison 

I have learned about the differences between the warehouses used today, and I have realised that each one is chosen depending on the infrastructure a company needs.

At the end of the day, for most of my projects I'll be using DuckDB because it runs locally on my PC, with no card at all, while most of the others need a card or have time limits. But after understanding how DuckDB works, and doing some research, I realised that the skills I learn with it can be used on any warehouse.

1. BigQuery (Google Cloud)

- Payment: On-demand, per TiB of data scanned; or Editions (pay for slot capacity).
- Is Compute Separate from Storage: Yes, serverless.
- Best-fit: Ad-hoc SQL analytics on large data; companies on Google Cloud.
- Accessible for free (students): Yes, the sandbox (10 GB storage, 1 TB queries/month, no card). The $300 trial needs a card.

2. Snowflake (runs on AWS, Azure or Google Cloud)

- Payment: Credits per second while a virtual warehouse is running (auto-suspend when idle) + storage per TB/month.
- Is Compute Separate from Storage: Yes; many warehouses can read the same data.
- Best-fit: Enterprise BI and SQL warehousing with little maintenance; multi-cloud companies.
- Accessible for free (students): 30-day trial with credits.

3. Databricks (runs on AWS, Azure or Google Cloud)

- Payment: DBUs (Databricks Units) per second + the cloud VMs and storage underneath.
- Is Compute Separate from Storage: Yes, lakehouse on object storage (S3, ADLS, GCS) with Delta/Iceberg tables.
- Best-fit: Spark data engineering, streaming, and machine learning on big data.
- Accessible for free (students): Yes, Databricks Free Edition (no card).

4. Redshift (AWS)

- Payment: Provisioned nodes per hour, or Redshift Serverless (RPU-hours).
- Is Compute Separate from Storage: Yes on RA3 nodes and Serverless; coupled on older node types.
- Best-fit: Predictable BI workloads in companies already on AWS.
- Accessible for free (students): Not really. An AWS account needs a card.

5. Azure Synapse (Azure)

- Payment: Dedicated SQL pools (per DWU per hour) or Serverless SQL (per TB processed).
- Is Compute Separate from Storage: Yes, data in Azure storage (ADLS Gen2).
- Best-fit: Existing Azure enterprise warehouses. Microsoft now points new projects to Fabric.
- Accessible for free (students): No free tier, but usable with Azure for Students credit ($100, no card).

6. Microsoft Fabric (Azure, SaaS)

- Payment: Capacity (F SKUs) shared by all Fabric tools: pipelines, Spark, warehouse, Power BI.
- Is Compute Separate from Storage: Yes, all engines share OneLake (Delta format).
- Best-fit: Companies already using Microsoft 365 and Power BI that want everything in one place.
- Accessible for free (students): 60-day trial, but it needs a Microsoft work/school account.