![Logo](https://github.com/Sam-G2027/Litchi-Spiral-Mission/blob/main/BlueSpiralRnd.png?raw=true)

# Litchi Spiral Mission Creator

A plugin to create a CSV file, for import into Litchi Hub

This plugin uses Point-N-Click to select the central point on a map. The Lat/Long are stored as the Point Of Interest for a spiral mission.

## Steps to Use:

1.  Open any QGIS project and select the Spiral Mission tool.              ![ToolTip](https://github.com/Sam-G2027/Litchi-Spiral-Mission/blob/main/Images/ToolBarTip.jpg?raw=true)
2.  Click on the map to select the POI, which will open the Parameters form.
3.  Adjust the parameters for Measurements, Radius, Number of Revolutions, Spiral direction, Speed, Altitude, etc.

## Parameter Info:

![Parameters](https://github.com/Sam-G2027/Litchi-Spiral-Mission/blob/main/Images/ParametersMid.JPG?raw=true)

Measurements – Imperial or Metric

Start and End Radius – Determines whether the flight will spiral from the middle out, or from the outside toward the center

Revolutions – Can include partial revolutions (tenths)

Segments – Num of divisions for each revolution (Waypoints per circle)

Direction – Clockwise or Counter-clockwise

Start bearing – Choose the angle (from North) to start the spiral

Start and End Speed – Allows speed to increase (or decrease), if desired

Start and End Altitude – AGL for the spiral mission (max of 400’)

POI Altitude – Used to keep the camera focused (max of 400’)

### By adjusting the parameters, you can create spiral missions that:

- spiral UP and OUT / UP and IN
- spiral DOWN and IN / DOWN and OUT
- spirals that are flat
- tight vertical spiral up (or down)
- start slow and get faster (or the reverse)

## Save:

Click Save to export the CSV file for import into Litchi Hub.
