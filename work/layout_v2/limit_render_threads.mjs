/* Runtime resource parameters only; Adu's rendering/colour/frame logic is unchanged. */
import cp from 'node:child_process';
import {syncBuiltinESMExports} from 'node:module';
const original=cp.spawn;
cp.spawn=function(command,args,options){
 if(/(^|[\\/])ffmpeg(?:\.exe)?$/i.test(String(command))){
  args=['-threads','2','-filter_threads','2',...args];
  args.splice(args.length-1,0,'-threads','2');
 }
 return original.call(this,command,args,options);
};
syncBuiltinESMExports();
