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
    // No frame at all and no resize handles of its own, as Electron frame:false (§457)
    if(args.contains("frameless"))main.setFlag(Qt::FramelessWindowHint);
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
    // The client's own maximize/restore (xdg_toplevel.set_maximized / unset_maximized), as a
    // client-side title bar button sends it. Separate steps so the runner can check each state.
    if(args.contains("maximize-request")) {
        QTimer::singleShot(600,&main,[&](){main.showMaximized();});
        QTimer::singleShot(2200,&main,[&](){main.showNormal();});
    }
    QTimer::singleShot(120000,&app,&QCoreApplication::quit);
    return app.exec();
}
