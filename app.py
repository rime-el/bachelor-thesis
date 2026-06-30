from flask import Flask, request, render_template, jsonify
import psycopg2
import requests as req #sends the wcps queries to rasdaman
import numpy as np
import base64  #encodes images so they can be displayed in the browser
import re  #extracts coordinates from the editable wcps query text
from io import BytesIO
from PIL import Image
#geometry processing
from shapely import wkt as shapely_wkt
from shapely.geometry import Polygon

app = Flask(__name__)

CRS      = "http://localhost:8080/def/crs/EPSG/0/4326"
RASDAMAN = "https://ows.rasdaman.org/rasdaman/ows"


def get_conn():
    return psycopg2.connect(
        dbname="geo_thesis",
        user="petauser",
        password="rime2006",
        host="localhost",
        port="5432"
    )


def swap_axes(wkt_string): #(lon,lat)->(lat,lon)
    geom = shapely_wkt.loads(wkt_string) #WKT into shapely geometry object
    return Polygon([(y,x) for x, y in geom.exterior.coords]).wkt

#construct WCPS query based on coverage and polygon selection
def build_wcps(coverage, swapped_wkt):
    if coverage == "BlueMarbleCov":
        return f"""for $c in ({coverage})
return encode(clip (crsTransform ($c,{{Lat:"http://www.opengis.net/def/crs/EPSG/0/4326",Long:"http://www.opengis.net/def/crs/EPSG/0/4326"}}),{swapped_wkt}, "{CRS}"),"png","{{\\"nodata\\": [0]}}")"""
    elif coverage == "RadianceColorScaled":
        return f"""for $c in ({coverage})
return encode(clip(crsTransform($c[ansi("2008-06-01T00:00:00Z")],{{Lat:"http://www.opengis.net/def/crs/EPSG/0/4326",Long:"http://www.opengis.net/def/crs/EPSG/0/4326"}}),{swapped_wkt}, "{CRS}"),"png", "{{\\"nodata\\": [0]}}")"""
    else:
        return f"""for $c in ({coverage})
return encode(clip(crsTransform($c[ansi("2010-01-01T00:00:00Z")],{{Lat:"http://www.opengis.net/def/crs/EPSG/0/4326",Long:"http://www.opengis.net/def/crs/EPSG/0/4326"}}),{swapped_wkt}, "{CRS}"),"png", "{{\\"nodata\\": [0]}}")"""

#create a bbox from the polygon to simplify wcps query for display
def build_display_wcps(coverage,swapped_wkt):
    geom= shapely_wkt.loads(swapped_wkt)
    minx,miny, maxx,maxy =geom.bounds
    bbox = (f"POLYGON (({minx:.4f} {miny:.4f}, {maxx:.4f} {miny:.4f}, "
            f"{maxx:.4f} {maxy:.4f}, {minx:.4f} {maxy:.4f}, {minx:.4f} {miny:.4f}))")
    return build_wcps(coverage, bbox)


def send_to_rasdaman(wcps_query):
    return req.post(RASDAMAN, data={
        "service":"WCS",
        "version":"2.0.1",
        "request": "ProcessCoverages",
        "query":wcps_query
    })


def process_image(png_bytes): # process raster image for web display
    img= Image.open(BytesIO(png_bytes)).convert("RGBA")
    arr = np.array(img)
    black =(arr[:, :, 0] == 0) & (arr[:, :, 1]== 0)&(arr[:, :, 2]==0)
    arr[black,3]=0
    buf =BytesIO()
    Image.fromarray(arr).save(buf,format="PNG")
    return base64.b64encode(buf.getvalue()).decode()

def extract_bounds_from_query(query): # extract bounding box from WCPS query polygon 
    match= re.search(r'POLYGON\s*\(\((.+?)\)\)',query,re.DOTALL)
    if not match:
        return None
    coords_str =match.group(1)
    pairs= re.findall(r'(-?[\d.]+)\s+(-?[\d.]+)',coords_str)
    if not pairs:
        return None
    lats= [float(p[0])for p in pairs]
    lons = [float(p[1])for p in pairs]
    ymin,ymax= min(lats), max(lats)
    xmin, xmax= min(lons),max(lons)
    return [[ymin, xmin],[ymax, xmax]]


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/regions")
def regions():
    conn=get_conn()
    cur=conn.cursor()
    cur.execute("SELECT name FROM polygons;")
    rows =cur.fetchall()
    cur.close()
    conn.close()
    return jsonify([r[0] for r in rows])


@app.route("/get_raster")
def get_raster():   #get user input
    polygon=request.args.get("polygon")
    coverage =request.args.get("coverage")

    conn =get_conn()
    cur= conn.cursor()
    # get WKT+bbox
    cur.execute("""
        SELECT ST_AsText(ST_Transform(geom, 4326)),
               ST_YMin(ST_Transform(geom, 4326)), ST_XMin(ST_Transform(geom, 4326)),
               ST_YMax(ST_Transform(geom, 4326)), ST_XMax(ST_Transform(geom, 4326))
        FROM polygons WHERE name = %s
    """, (polygon,))
    row= cur.fetchone()
    cur.close()
    conn.close()
    #compute map for bounds display
    wkt_geom,ymin, xmin,ymax,xmax= row
    bounds= [[ymin, xmin], [ymax, xmax]]
    swapped=swap_axes(wkt_geom) # swap axes
    wcps_query= build_wcps(coverage, swapped) # build WCPS query


    resp = send_to_rasdaman(wcps_query)
    if not resp.headers.get("Content-Type","").startswith("image"):
        return jsonify({"error": resp.text}),502
    #image(base64)&bounds
    return jsonify({
        "image":"data:image/png;base64," + process_image(resp.content),
        "bounds":bounds
    })


@app.route("/get_query")
# retrieve polygon geometry
# build a simplified WCPS query
def get_query():
    polygon= request.args.get("polygon")
    coverage= request.args.get("coverage")

    conn= get_conn()
    cur =conn.cursor()
    cur.execute("SELECT ST_AsText(ST_Transform(geom, 4326)) FROM polygons WHERE name = %s", (polygon,))
    row=cur.fetchone()
    cur.close()
    conn.close()
    if not row:
        return jsonify({"error": "Polygon not found"}),404

    swapped=swap_axes(row[0])
    return jsonify({"query": build_display_wcps(coverage,swapped)})


@app.route("/run_query", methods=["POST"])
def run_query():   #get polygone and custom wcps query from request body
    body = request.get_json(force=True)
    polygon= body.get("polygon")
    raw_query =body.get("query","").strip()

    if not raw_query:
        return jsonify({"error": "Query is empty"}),400

    resp =send_to_rasdaman(raw_query)
    # check if response is a valid image
    if not resp.headers.get("Content-Type","").startswith("image"):
        return jsonify({"error": resp.text}),502
    # extract bounds directly from the query
    bounds= extract_bounds_from_query(raw_query)
    return jsonify({
        "image":"data:image/png;base64,"+ process_image(resp.content),
        "bounds": bounds
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8000, debug=True)
