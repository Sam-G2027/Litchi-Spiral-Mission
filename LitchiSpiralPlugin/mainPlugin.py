import csv
import math
import os

from qgis.PyQt.QtCore import Qt, QPointF, QRectF
from qgis.PyQt.QtGui import (
    QColor,
    QIcon,
    QImage,
    QPainter,
    QPainterPath,
    QPen,
)
from qgis.PyQt.QtWidgets import (
    QAction,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)
from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsProject,
)
from qgis.gui import QgsMapToolEmitPoint


EARTH_RADIUS_M = 6378137.0
FT_TO_M = 0.3048
M_TO_FT = 1.0 / FT_TO_M
MPH_TO_MPS = 0.44704
KMH_TO_MPS = 1.0 / 3.6
MPH_TO_KMH = 1.609344

FIRST_WAYPOINT_CURVE_SIZE_FT = 0.656168


def create_icon_png(path):
    """Draw and save a simple spiral/POI toolbar icon."""
    image = QImage(64, 64, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)

    # Blue rounded-square background.
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#1976d2"))
    painter.drawRoundedRect(QRectF(2, 2, 60, 60), 12, 12)

    # Smooth white spiral path, with no arrowhead.
    spiral = QPainterPath()
    spiral.moveTo(44, 17)
    spiral.cubicTo(56, 25, 53, 44, 40, 50)
    spiral.cubicTo(25, 56, 12, 45, 14, 31)
    spiral.cubicTo(16, 17, 31, 11, 41, 18)
    spiral.cubicTo(51, 25, 47, 38, 38, 42)
    spiral.cubicTo(29, 46, 22, 39, 24, 32)
    spiral.cubicTo(25, 26, 31, 24, 36, 28)

    painter.setBrush(Qt.NoBrush)
    painter.setPen(
        QPen(
            QColor("#ffffff"),
            3.5,
            Qt.SolidLine,
            Qt.RoundCap,
            Qt.RoundJoin,
        )
    )
    painter.drawPath(spiral)

    # POI marker.
    painter.setBrush(QColor("#ffeb3b"))
    painter.setPen(QPen(QColor("#ffffff"), 1.5))
    painter.drawEllipse(QPointF(35, 32), 3.5, 3.5)

    painter.end()
    image.save(path, "PNG")


def destination(lat_deg, lon_deg, bearing_deg, distance_m):
    """Return destination latitude/longitude for a bearing and distance."""
    lat1 = math.radians(lat_deg)
    lon1 = math.radians(lon_deg)
    bearing = math.radians(bearing_deg)
    angular_distance = distance_m / EARTH_RADIUS_M

    lat2 = math.asin(
        math.sin(lat1) * math.cos(angular_distance)
        + math.cos(lat1)
        * math.sin(angular_distance)
        * math.cos(bearing)
    )
    lon2 = lon1 + math.atan2(
        math.sin(bearing)
        * math.sin(angular_distance)
        * math.cos(lat1),
        math.cos(angular_distance)
        - math.sin(lat1) * math.sin(lat2),
    )

    lon_result = (math.degrees(lon2) + 540.0) % 360.0 - 180.0
    return math.degrees(lat2), lon_result


def bearing_to(lat1, lon1, lat2, lon2):
    """Initial bearing clockwise from north, from point 1 to point 2."""
    lat1, lon1, lat2, lon2 = map(
        math.radians, (lat1, lon1, lat2, lon2)
    )
    dlon = lon2 - lon1

    y = math.sin(dlon) * math.cos(lat2)
    x = (
        math.cos(lat1) * math.sin(lat2)
        - math.sin(lat1)
        * math.cos(lat2)
        * math.cos(dlon)
    )
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def distance_m(point1, point2):
    """Great-circle horizontal distance between (latitude, longitude) points."""
    lat1, lon1 = map(math.radians, point1)
    lat2, lon2 = map(math.radians, point2)
    dlat = lat2 - lat1
    dlon = lon2 - lon1

    h = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(dlon / 2.0) ** 2
    )
    return 2.0 * EARTH_RADIUS_M * math.asin(
        min(1.0, math.sqrt(h))
    )


class LitchiSpiral:
    def __init__(self, iface):
        self.iface = iface
        self.plugin_dir = os.path.dirname(os.path.abspath(__file__))
        self.action = None
        self.tool = None
        self.previous_tool = None
        self.poi = None
        self.dlg = None

    def initGui(self):
        icon_path = os.path.join(self.plugin_dir, "BlueSpiral.png")

        if not os.path.exists(icon_path):
            create_icon_png(icon_path)

        self.action = QAction(
            QIcon(icon_path),
            "Litchi Spiral",
            self.iface.mainWindow(),
        )
        self.action.setToolTip(
            "<b>Pick a POI and export a spiral Litchi CSV</b>"
        )
        self.action.triggered.connect(self.start_pick)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&Litchi Spiral", self.action)

    def unload(self):
        canvas = self.iface.mapCanvas()
        if self.tool and canvas.mapTool() is self.tool:
            canvas.unsetMapTool(self.tool)

        if self.action:
            self.iface.removeToolBarIcon(self.action)
            self.iface.removePluginMenu("&Litchi Spiral", self.action)
            self.action.deleteLater()

    def start_pick(self):
        canvas = self.iface.mapCanvas()

        if canvas.mapTool() is not self.tool:
            self.previous_tool = canvas.mapTool()

        if self.tool is None:
            self.tool = QgsMapToolEmitPoint(canvas)
            self.tool.canvasClicked.connect(self.on_map_clicked)

        if self.dlg:
            self.dlg.hide()

        canvas.setMapTool(self.tool)
        self.iface.messageBar().pushInfo(
            "Litchi Spiral",
            "Click the spiral center (POI) on the map.",
        )

    def on_map_clicked(self, point, button):
        if button != Qt.LeftButton:
            return

        canvas = self.iface.mapCanvas()
        source_crs = canvas.mapSettings().destinationCrs()
        wgs84 = QgsCoordinateReferenceSystem("EPSG:4326")

        try:
            transform = QgsCoordinateTransform(
                source_crs,
                wgs84,
                QgsProject.instance(),
            )
            wgs_point = transform.transform(point)
            self.poi = (wgs_point.y(), wgs_point.x())
        except Exception as exc:
            QMessageBox.critical(
                self.iface.mainWindow(),
                "Coordinate transform failed",
                str(exc),
            )
            return

        if self.tool and canvas.mapTool() is self.tool:
            if self.previous_tool:
                canvas.setMapTool(self.previous_tool)
            else:
                canvas.unsetMapTool(self.tool)

        self.show_form()

    def make_double_spin(self, minimum, maximum, value, decimals=1):
        spin = QDoubleSpinBox()
        spin.setRange(minimum, maximum)
        spin.setDecimals(decimals)
        spin.setValue(value)
        return spin

    def show_form(self):
        if self.dlg is None:
            self.dlg = QDialog(self.iface.mainWindow())
            self.dlg.setWindowTitle("Spiral flight parameters")
            layout = QVBoxLayout(self.dlg)
            form = QFormLayout()

            self.coord_label = QLabel()
            form.addRow("POI (latitude, longitude)", self.coord_label)

            self.units = QComboBox()
            self.units.addItems(["Imperial", "Metric"])
            self.units.currentIndexChanged.connect(self.update_unit_labels)
            form.addRow("Measurements", self.units)

            self.radius_label = QLabel()
            self.start_radius = self.make_double_spin(
                0, 1000, 100, 1
            )
            self.end_radius = self.make_double_spin(
                0, 1000, 400, 1
            )
            form.addRow(self.radius_label, self.start_radius)
            self.end_radius_label = QLabel()
            form.addRow(self.end_radius_label, self.end_radius)

            self.revolutions = QDoubleSpinBox()
            self.revolutions.setRange(1.0, 10.0)
            self.revolutions.setDecimals(1)
            self.revolutions.setValue(2)
            form.addRow("Revolutions", self.revolutions)

            self.points_per_rev = QSpinBox()
            self.points_per_rev.setRange(4, 100)
            self.points_per_rev.setValue(24)
            form.addRow("Segments per revolution", self.points_per_rev)

            self.direction = QComboBox()
            self.direction.addItems(["Clockwise", "Counterclockwise"])
            form.addRow("Spiral direction", self.direction)

            self.start_angle = self.make_double_spin(0, 360, 0, 1)
            form.addRow("Starting bearing from north (°)", self.start_angle)

            self.speed_label = QLabel()
            self.start_speed = self.make_double_spin(0.1, 100, 10, 2)
            self.end_speed = self.make_double_spin(0.1, 100, 10, 2)
            form.addRow(self.speed_label, self.start_speed)
            self.end_speed_label = QLabel()
            form.addRow(self.end_speed_label, self.end_speed)

            self.altitude_label = QLabel()
            self.start_alt = self.make_double_spin(10, 400, 100, 1)
            self.end_alt = self.make_double_spin(10, 400, 100, 1)
            form.addRow(self.altitude_label, self.start_alt)
            self.end_alt_label = QLabel()
            form.addRow(self.end_alt_label, self.end_alt)

            self.poi_alt_label = QLabel()
            self.poi_alt = self.make_double_spin(0, 400, 0, 1)
            form.addRow(self.poi_alt_label, self.poi_alt)

            layout.addLayout(form)

            pick_again = QPushButton("Pick a different POI")
            pick_again.clicked.connect(self.start_pick)
            layout.addWidget(pick_again)

            note = QLabel(
                "Waypoint and POI altitudes are above takeoff. "
                "The CSV uses gimbal mode 2 (Interpolate) and exports "
                "a calculated pitch at every waypoint. In Litchi Hub, "
                "set Heading Mode to Custom/POI to use the exported "
                "aircraft headings. Check the imported route and "
                "settings before flight."
            )
            note.setWordWrap(True)
            layout.addWidget(note)

            buttons = QDialogButtonBox(
                QDialogButtonBox.Save | QDialogButtonBox.Cancel
            )
            buttons.accepted.connect(self.export_csv)
            buttons.rejected.connect(self.dlg.reject)
            layout.addWidget(buttons)

            self.update_unit_labels()

        self.coord_label.setText(
            f"{self.poi[0]:.7f}, {self.poi[1]:.7f}"
        )
        self.dlg.show()
        self.dlg.raise_()
        self.dlg.activateWindow()

    def update_unit_labels(self):
        """Switch displayed units while preserving the physical values."""
        metric = self.units.currentIndex() == 1

        # Change ranges first so the converted value is not clamped.
        if metric:
            self.start_radius.setRange(0, 304.8)
            self.end_radius.setRange(0, 304.8)
            self.start_alt.setRange(10, 121.92)
            self.end_alt.setRange(10, 121.92)
            self.poi_alt.setRange(0, 121.92)
            self.start_speed.setRange(0.1, 160.93)
            self.end_speed.setRange(0.1, 160.93)

            self.start_radius.setValue(self.start_radius.value() * FT_TO_M)
            self.end_radius.setValue(self.end_radius.value() * FT_TO_M)
            self.start_alt.setValue(self.start_alt.value() * FT_TO_M)
            self.end_alt.setValue(self.end_alt.value() * FT_TO_M)
            self.poi_alt.setValue(self.poi_alt.value() * FT_TO_M)
            self.start_speed.setValue(self.start_speed.value() * MPH_TO_KMH)
            self.end_speed.setValue(self.end_speed.value() * MPH_TO_KMH)

            self.radius_label.setText("Start radius (m)")
            self.end_radius_label.setText("End radius (m)")
            self.speed_label.setText("Starting speed (km/h)")
            self.end_speed_label.setText("Ending speed (km/h)")
            self.altitude_label.setText("Starting altitude (m)")
            self.end_alt_label.setText("Ending altitude (m)")
            self.poi_alt_label.setText("POI altitude (m above takeoff)")
        else:
            self.start_radius.setRange(0, 1000)
            self.end_radius.setRange(0, 1000)
            self.start_alt.setRange(10, 400)
            self.end_alt.setRange(10, 400)
            self.poi_alt.setRange(0, 400)
            self.start_speed.setRange(0.1, 100)
            self.end_speed.setRange(0.1, 100)

            self.start_radius.setValue(self.start_radius.value() * M_TO_FT)
            self.end_radius.setValue(self.end_radius.value() * M_TO_FT)
            self.start_alt.setValue(self.start_alt.value() * M_TO_FT)
            self.end_alt.setValue(self.end_alt.value() * M_TO_FT)
            self.poi_alt.setValue(self.poi_alt.value() * M_TO_FT)
            self.start_speed.setValue(
                self.start_speed.value() / MPH_TO_KMH
            )
            self.end_speed.setValue(
                self.end_speed.value() / MPH_TO_KMH
            )

            self.radius_label.setText("Start radius (ft)")
            self.end_radius_label.setText("End radius (ft)")
            self.speed_label.setText("Starting speed (mph)")
            self.end_speed_label.setText("Ending speed (mph)")
            self.altitude_label.setText("Starting altitude (ft)")
            self.end_alt_label.setText("Ending altitude (ft)")
            self.poi_alt_label.setText("POI altitude (ft above takeoff)")

    def export_csv(self):
        if self.poi is None:
            QMessageBox.warning(
                self.dlg,
                "Missing POI",
                "Pick a map point first.",
            )
            return

        metric = self.units.currentIndex() == 1

        # Convert form values to internal metric distances for geometry.
        if metric:
            start_radius_m = self.start_radius.value()
            end_radius_m = self.end_radius.value()
        else:
            start_radius_m = self.start_radius.value() * FT_TO_M
            end_radius_m = self.end_radius.value() * FT_TO_M

        if start_radius_m <= 0 or end_radius_m <= 0:
            QMessageBox.warning(
                self.dlg,
                "Radius must be greater than zero",
                "Use nonzero start and end radii so every waypoint "
                "has a defined heading toward the POI.",
            )
            return

        revolutions = self.revolutions.value()
        segments_per_revolution = self.points_per_rev.value()
        segment_count = round(revolutions * segments_per_revolution)
        waypoint_count = segment_count + 1

        if waypoint_count > 1000:
            QMessageBox.warning(
                self.dlg,
                "Too many waypoints",
                "Reduce revolutions or segments per revolution.",
            )
            return

        clockwise = self.direction.currentIndex() == 0
        direction_sign = 1.0 if clockwise else -1.0
        start_bearing = self.start_angle.value()
        poi_lat, poi_lon = self.poi

        points = []
        for index in range(waypoint_count):
            fraction = index / segment_count
            radius_m = start_radius_m + (
                end_radius_m - start_radius_m
            ) * fraction
            bearing_deg = (
                start_bearing
                + direction_sign * 360.0 * revolutions * fraction
            )
            points.append(
                destination(
                    poi_lat,
                    poi_lon,
                    bearing_deg,
                    radius_m,
                )
            )

        # Litchi curve size is exported in feet.
        curve_sizes_ft = []
        for index in range(waypoint_count):
            if index == 0 or index == waypoint_count - 1:
                curve_sizes_ft.append(FIRST_WAYPOINT_CURVE_SIZE_FT)
            else:
                next_distance_ft = (
                    distance_m(points[index], points[index + 1]) * M_TO_FT
                )
                curve_sizes_ft.append(0.75 * (next_distance_ft / 2.0))

        path, _ = QFileDialog.getSaveFileName(
            self.dlg,
            "Save Litchi CSV",
            "spiral_mission.csv",
            "CSV files (*.csv)",
        )
        if not path:
            return
        if not path.lower().endswith(".csv"):
            path += ".csv"

        headers = [
            "latitude",
            "longitude",
            "altitude(ft)",
            "heading(deg)",
            "curvesize(ft)",
            "rotationdir",
            "gimbalmode",
            "gimbalpitchangle",
        ]
        for number in range(1, 16):
            headers.extend(
                [
                    f"actiontype{number}",
                    f"actionparam{number}",
                ]
            )
        headers.extend(
            [
                "altitudemode",
                "speed(m/s)",
                "poi_latitude",
                "poi_longitude",
                "poi_altitude(ft)",
                "poi_altitudemode",
                "photo_timeinterval",
                "photo_distinterval",
            ]
        )

        # Convert output values to the units required by the Litchi CSV.
        if metric:
            poi_alt_ft = self.poi_alt.value() * M_TO_FT
            start_alt_ft = self.start_alt.value() * M_TO_FT
            end_alt_ft = self.end_alt.value() * M_TO_FT
            start_speed_mps = self.start_speed.value() * KMH_TO_MPS
            end_speed_mps = self.end_speed.value() * KMH_TO_MPS
        else:
            poi_alt_ft = self.poi_alt.value()
            start_alt_ft = self.start_alt.value()
            end_alt_ft = self.end_alt.value()
            start_speed_mps = self.start_speed.value() * MPH_TO_MPS
            end_speed_mps = self.end_speed.value() * MPH_TO_MPS

        try:
            with open(
                path,
                "w",
                newline="",
                encoding="utf-8-sig",
            ) as csv_file:
                writer = csv.writer(csv_file)
                writer.writerow(headers)

                for index, (lat, lon) in enumerate(points):
                    fraction = index / segment_count
                    altitude_ft = start_alt_ft + (
                        end_alt_ft - start_alt_ft
                    ) * fraction
                    speed_mps = start_speed_mps + (
                        end_speed_mps - start_speed_mps
                    ) * fraction

                    # Aircraft yaw heading toward the POI.
                    heading_deg = bearing_to(
                        lat,
                        lon,
                        poi_lat,
                        poi_lon,
                    )

                    horizontal_distance_m = distance_m(
                        (lat, lon),
                        (poi_lat, poi_lon),
                    )
                    vertical_difference_m = (
                        poi_alt_ft - altitude_ft
                    ) * FT_TO_M
                    gimbal_pitch_deg = math.degrees(
                        math.atan2(
                            vertical_difference_m,
                            horizontal_distance_m,
                        )
                    )

                    # Litchi's documented interpolate pitch range.
                    gimbal_pitch_deg = max(
                        -90.0,
                        min(20.0, gimbal_pitch_deg),
                    )

                    row = [
                        f"{lat:.8f}",
                        f"{lon:.8f}",
                        f"{altitude_ft:.2f}",
                        f"{heading_deg:.2f}",
                        f"{curve_sizes_ft[index]:.6f}",
                        "0",
                        "2",
                        f"{gimbal_pitch_deg:.2f}",
                    ]

                    # Fifteen action slots; -1 means no action.
                    for _ in range(15):
                        row.extend(["-1", "0"])

                    row.extend(
                        [
                            "0",
                            f"{speed_mps:.3f}",
                            f"{poi_lat:.8f}",
                            f"{poi_lon:.8f}",
                            f"{poi_alt_ft:.2f}",
                            "0",
                            "-1",
                            "-1",
                        ]
                    )
                    writer.writerow(row)

        except OSError as exc:
            QMessageBox.critical(
                self.dlg,
                "Export failed",
                str(exc),
            )
            return

        QMessageBox.information(
            self.dlg,
            "CSV exported",
            f"Saved {waypoint_count} waypoints to:\n{path}\n\n"
            "Import the CSV into Litchi Hub. Set Heading Mode to "
            "Custom/POI, then inspect the route, altitudes, and "
            "gimbal pitches.",
        )
