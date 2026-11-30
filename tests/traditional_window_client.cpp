// SPDX-License-Identifier: GPL-2.0-or-later
// Disposable Wayland client: each window has real protocol size hints/transient relationships.
#include <QGuiApplication>
#include <QTimer>
#include <QRasterWindow>
#include <QPainter>
#include <QMouseEvent>
class Window : public QRasterWindow {
public:
    bool draggable=false;
private:
    void mousePressEvent(QMouseEvent *event) override {
        if(draggable&&event->button()==Qt::LeftButton)startSystemMove();
    }
    void paintEvent(QPaintEvent*) override { QPainter painter(this); painter.fillRect(QRect(QPoint(0,0),size()),Qt::darkGray); }
};
int main(int argc, char** argv) {
    QGuiApplication app(argc, argv);
    const auto args=app.arguments();
    if(args.size()<4)return 2;
    app.setDesktopFileName(args[1]);
    Window main;
    main.draggable=args.contains("drag");
    main.setTitle("BWM geometry fixture");
    main.resize(args[2].toInt(),args[3].toInt());
    if(args.contains("fixed")) {
        main.setMinimumSize(main.size());main.setMaximumSize(main.size());
    }
    main.show();
    Window child;
    if(args.contains("dialog")) {
        child.setTitle("BWM geometry dialog");child.setTransientParent(&main);
        child.resize(420,280);child.show();
    }
    if(args.contains("late"))QTimer::singleShot(700,&main,[&](){main.resize(4000,2400);});
    QTimer::singleShot(120000,&app,&QCoreApplication::quit);
    return app.exec();
}
