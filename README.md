Integrated Vector/Datacube Service 
___________________________________

AUTHOR:
Rime El Gharib 
Bachelor thesis CS-2026
Supervisor: Prof. P. Baumann


OVERVIEW:
This project is a geo web service that clips raster datacube coverages 
to user-selected polygon regions using WCPS, and displays the result 
on an interactive Leaflet map.

REQUIREMENTS:
_Python 3.12.3
_PostgreSQL 16 + PostGIS 3.4
_Public Rasdaman server (https://ows.rasdaman.org)

SETUP:
1) Connect to the VM
ssh username@46.62.146.2

2) Activate the virtual environment
source ras_env/bin/activate

After activating the virtual environment:
(ras_env) user@vm-host:~$

3) Install dependencies
Note: The virtual environment (ras_env) is not included in the project files.
To recreate it, run:
python3 -m venv ras_env
source ras_env/bin/activate

Then install the required dependencies :
(ras_env) user@vm-host:~$ pip install flask psycopg2-binary requests shapely pillow numpy 

4) Set up the vector database:
   a. Open PostgreSQL shell (as postgres user)
   user@vm-host:~$ sudo -u postgres psql
   postgres=#
   b. Create the database
   postgres=# CREATE DATABASE geo_thesis;
   c. Connect to the database
   postgres=#\c geo_thesis
   geo_thesis=#
   d. Enable PostGIS
   geo_thesis=# CREATE EXTENSION postgis;
   e. Create the polygons table
   geo_thesis=# CREATE TABLE polygons (name TEXT PRIMARY KEY,geom GEOMETRY(Polygon,4326));
   f. Insert polygons
   geo_thesis=# INSERT INTO polygons (name,geom) VALUES ('Germany',ST_GeomFromText('POLYGON((...))',4326));
   Additional polygons can be added using the same query. The new entries will appear in the dropdown after refresh.
   g. Verify insertion
   geo_thesis=# SELECT name,ST_SRID(geom),ST_GeometryType(geom) FROM polygons; 
   h. Exit PostgreSQL
   geo_thesis=# \q

RUN:
(ras_env) user@vm-host:~$python3 app.py
Open browser at http://46.62.146.2:8000

PROJECT STRUCTURE:
   app.py          — Flask backend
   templates/
   └── index.html  — Frontend 
   ras_env/        — Python virtual environment
   README.md       — This file

USAGE:
Load Raster:
   Select a region and coverage, click Load Raster.
   The clipped raster appears on the map.
   The WCPS query appears in the textarea.
Run Query:
   Edit the query in the textarea.
   Click Run Query to send it directly to Rasdaman.
   The clipped raster result is displayed on the map.

LIMITATIONS:
   -MultiPolygon not supported 
   -Timestamps for 3D coverages are hardcoded
   -No query validation before sending to Rasdaman

 
