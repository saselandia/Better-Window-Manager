// SPDX-License-Identifier: GPL-2.0-or-later
import QtQuick
import QtQuick.Controls
import org.bwm.monitor as Bwm
Window {
 width:1100;height:500;visible:true
 Loader {
  id:apps;anchors.fill:parent
  source:Qt.resolvedUrl("file://"+Qt.application.arguments[Qt.application.arguments.length-1]+"/share/ksysguard/sensorfaces/org.kde.ksysguard.applicationstable/contents/ui/ApplicationsTableView.qml")
  onLoaded:{item.enabledColumns=["appName","usage","memory"];item.filterString="BWM"; item.columnWidths=[0.6,0.2,0.2]; item.columnDisplay={"appName":"text","usage":"text","memory":"text"};}
 }
 Loader {
  id:processes;visible:false
  source:Qt.resolvedUrl("file://"+Qt.application.arguments[Qt.application.arguments.length-1]+"/share/ksysguard/sensorfaces/org.kde.ksysguard.processtable/contents/ui/ProcessTableView.qml")
  onLoaded:{item.enabledColumns=["name","pid","usage","memory"];item.bwmOnly=true;}
 }
 Timer {
  interval:500;running:true;repeat:true
  property int attempts:0
  onTriggered:{
   attempts++;
   if(apps.status===Loader.Error || processes.status===Loader.Error){Qt.exit(2);return;}
   if(attempts<6)return;
   if(apps.item && processes.item){
    const model=apps.item.sourceModel;
    for(let r=0;r<model.rowCount();r++){
     if(model.data(model.index(r,0),256)==="BWM"){
      const pids=model.data(model.index(r,0),258);
      if(!pids || !pids.length)continue;
      if(model.nameColumn!==model.enabledAttributes.indexOf("appName")){console.error("Stale column mapping");Qt.exit(6);return;}
      if(apps.item.model.rowCount()!==1 || apps.item.rows!==1)continue;
      if(!processes.item.processModel.flatList){console.error("BWM filter is not flat");Qt.exit(4);return;}
      if(processes.item.model.rowCount()!==pids.length)continue;
      let observed=[];
      const pm=processes.item.model;
      for(let n=0;n<pm.rowCount();n++)observed.push(pm.data(pm.index(n,1),256));
      if(observed.some(pid=>!pids.includes(pid))){console.error("Unrelated process included");Qt.exit(5);return;}
      console.log("BWM_NATIVE_TABLE="+JSON.stringify({name:"BWM",cpu:model.data(model.index(r,1),256),memoryKiB:model.data(model.index(r,2),256),members:pids.length,processRows:observed.length,visibleRows:apps.item.model.rowCount(),viewRows:apps.item.rows,display:apps.item.model.data(apps.item.model.index(0,0),0),visibleColumns:apps.item.model.columnCount(),attributes:model.enabledAttributes,hidden:model.hiddenAttributes}));
      apps.item.grabToImage(result=>{result.saveToFile(Qt.application.arguments[Qt.application.arguments.length-2]);Qt.quit();});
      stop();return;
     }
    }
   }
   if(attempts>12){console.error("Native table check timed out");Qt.exit(3);}
  }
 }
}
