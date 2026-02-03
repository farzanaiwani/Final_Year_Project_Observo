import threading
import time
import queue

# 1. THE SHARED PIPE (The "Queue")
# In your app, this is what is getting mismatched/re-created.
event_queue = queue.Queue()

class MockYOLOEngine(threading.Thread):
    def __init__(self, output_queue):
        super().__init__(daemon=True)
        self.output_queue = output_queue
        self.queue_id = hex(id(self.output_queue))
        print(f"[ENGINE] Initialized with Queue ID: {self.queue_id}")

    def run(self):
        print("[ENGINE] Fake Webcam starting...")
        time.sleep(2) # Simulate camera warm up
        
        print("[ENGINE] Found a phone! Sending to queue...")
        # This matches your [L4-ENQUEUE] logic
        self.output_queue.put(("phone_detected", {"confidence": 0.95}))
        print(f"[ENGINE] Put event in Queue ID: {self.queue_id}. QSize: {self.output_queue.qsize()}")

def run_standalone_test():
    print("=== STARTING END-TO-END FLOW TEST ===")
    main_queue_id = hex(id(event_queue))
    print(f"[MAIN] Monitoring Queue ID: {main_queue_id}")

    # Start the "Engine" thread
    engine = MockYOLOEngine(event_queue)
    engine.start()

    # 2. THE HEARTBEAT (The "Orchestrator" Loop)
    print("[MAIN] Starting Heartbeat check (30 seconds limit)...")
    start_time = time.time()
    
    while time.time() - start_time < 30:
        try:
            # This is your [L3] get_nowait() logic
            event_type, data = event_queue.get_nowait()
            print(f"\n[!!! SUCCESS !!!] RECEIVED: {event_type} with data {data}")
            print(f"[MAIN] Dequeued from ID: {main_queue_id}")
            return # EXIT TEST - IT WORKS
        except queue.Empty:
            # Just keep checking like your timer does
            pass
        
        time.sleep(0.5)
        print(".", end="", flush=True)

    print("\n[FAILURE] Timeout: No event received. This means the IDs mismatched or the thread died.")

if __name__ == "__main__":
    run_standalone_test()