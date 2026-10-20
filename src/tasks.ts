/** Yield between offline film samples without background-tab timer throttling.
 * Message tasks keep UI/cancellation responsive while preserving frame timing. */
export function yieldTask(){
 return new Promise<void>(resolve=>{const channel=new MessageChannel();channel.port1.onmessage=()=>{channel.port1.close();channel.port2.close();resolve()};channel.port2.postMessage(null)});
}
/** Wait asynchronously rather than letting PNG readback block the page behind
 * a long queue of film samples. This also bounds in-flight graphics work. */
export async function waitForGpu(gl:WebGL2RenderingContext){
 const fence=gl.fenceSync(gl.SYNC_GPU_COMMANDS_COMPLETE,0);if(!fence)throw new Error('Could not synchronize the graphics context.');gl.flush();
 try{for(;;){if(gl.isContextLost())throw new Error('The graphics context was lost.');const status=gl.clientWaitSync(fence,0,0);if(status===gl.ALREADY_SIGNALED||status===gl.CONDITION_SATISFIED)return;if(status===gl.WAIT_FAILED)throw new Error('Graphics synchronization failed.');await yieldTask();}}finally{gl.deleteSync(fence);}
}
