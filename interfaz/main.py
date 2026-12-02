import sys
from PySide6.QtWidgets import QApplication
from vision.gui import Window

def main():
    app=QApplication(sys.argv); app.setApplicationName('Vision Baterias'); window=Window(); window.show(); return app.exec()

if __name__=='__main__':
    sys.exit(main())
