# Deployment view

Mermaid source. GitHub renders it; the drawn version is in the readable design document.

```mermaid
C4Deployment
  title Seva deployment: laptop demo and hosted pilot
  Deployment_Node(br, "Phone or laptop browser", "Installed PWA") {
    Container(web, "Web app", "React PWA")
  }
  Deployment_Node(lap, "Laptop", "Docker Compose") {
    Container(lapi, "seva-api", "uvicorn", "API that serves the built web app; demo role switcher on")
    Container(lwrk, "seva-worker", "Python", "Worker loop plus simulators")
    ContainerDb(ldb, "postgres", "PostgreSQL", "Repeatable fictional seed")
  }
  Deployment_Node(host, "Hosted pilot (M5)", "Managed services, one region") {
    Container(hapi, "Web service", "Same image", "API and web app over HTTPS; demo login cannot be enabled")
    Container(hwrk, "Worker service", "Same image", "Worker command; live and simulated credentials kept apart")
    ContainerDb(hdb, "Managed PostgreSQL", "PostgreSQL", "Daily backups, tested restore, RLS on")
  }
  Rel(web, lapi, "local URL")
  Rel(web, hapi, "HTTPS")
  Rel(lapi, ldb, "SQL")
  Rel(lwrk, ldb, "SQL")
  Rel(hapi, hdb, "SQL")
  Rel(hwrk, hdb, "SQL")
```
