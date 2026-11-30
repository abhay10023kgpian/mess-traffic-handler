from app.main import app

def main():    
    try:
        while(True):
            question = input("Enter your question with atleast one day of week (or 'exit' to quit): ")
            if question.lower() == 'exit':
                break
            
            result = app.invoke({"question": question})
            print(f"\nRESPONSE:\n{result['response']}\n")

    except KeyboardInterrupt as key:
        print("\nExiting...")
        
    except Exception as e:
        print(f"found error {e}")

if __name__ == "__main__":
    main()